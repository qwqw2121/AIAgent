import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from deepeval.metrics import AnswerRelevancyMetric, FaithfulnessMetric
from langfuse import get_client

from eval.deep_eval.adapter import build_case, TRACE_IDS
from eval.deep_eval.test_agent import CASES, judge

RUN = os.getenv("EVAL_RUN", "baseline")
OUT = Path("eval/baselines") / RUN
if OUT.exists():
    sys.exit(f"{OUT} 已存在，换一个 EVAL_RUN，避免覆盖")
OUT.mkdir(parents=True)


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


langfuse = get_client()
records = []

for question, tools, expected_args in CASES:
    rec = {"question": question, "scores": {}, "reasons": {}}
    start = time.time()
    try:
        case = build_case(question, tools)
        called = [{"name": t.name, "args": t.input_parameters} for t in case.tools_called]
        names = {c["name"] for c in called}
        rec.update(
            trace_id=TRACE_IDS.get(question),
            answer=case.actual_output,
            tools_called=called,
            retrieval_context=case.retrieval_context,
            tool_ok=set(tools) <= names if tools else not names,
            args_ok=None if not expected_args else any(
                c["name"] == tools[0]
                and all(c["args"].get(k) == v for k, v in expected_args.items())
                for c in called),
        )
        metrics = [AnswerRelevancyMetric(model=judge)]
        if case.retrieval_context:
            metrics.append(FaithfulnessMetric(model=judge))
        for m in metrics:
            m.measure(case)
            name = m.__class__.__name__
            rec["scores"][name] = m.score
            rec["reasons"][name] = m.reason
            if rec["trace_id"]:
                langfuse.create_score(trace_id=rec["trace_id"], name=name,
                                      value=float(m.score), comment=m.reason,
                                      metadata={"run": RUN})
    except Exception as e:
        rec["error"] = f"{type(e).__name__}: {e}"  # 失败也记录，不中断整批
    rec["eval_seconds"] = round(time.time() - start, 1)
    records.append(rec)
    with open(OUT / "cases.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")

avg = {}
for name in ("AnswerRelevancyMetric", "FaithfulnessMetric"):
    values = [r["scores"][name] for r in records if name in r["scores"]]
    if values:
        avg[name] = {"mean": round(sum(values) / len(values), 3), "n": len(values)}

summary = {
    "run": RUN,
    "time": datetime.now().isoformat(timespec="seconds"),
    "git_commit": git("rev-parse", "--short", "HEAD"),
    "git_dirty": bool(git("status", "--porcelain", "--untracked-files=no")),
    "config": {k: os.getenv(k) for k in (
        "LLM_MODEL", "EVAL_MODEL", "LLM_EMBEDING", "RERANK_ENABLED", "RERANK_MODEL")},
    "total": len(records),
    "errors": sum("error" in r for r in records),
    "tool_ok": sum(r.get("tool_ok") is True for r in records),
    "args_ok": sum(r.get("args_ok") is True for r in records),
    "args_checked": sum(r.get("args_ok") is not None for r in records),
    "metrics": avg,
}
(OUT / "summary.json").write_text(
    json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
langfuse.flush()
print(json.dumps(summary, ensure_ascii=False, indent=2))