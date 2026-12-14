"""
检索评测（项目根目录运行，直接调检索函数，不经过 Agent）
  python eval/retrieval_eval.py pool   # 生成待标注文件 eval/pool.md
  python eval/retrieval_eval.py run    # 按 relevant_ids 计算指标
  RERANK_ENABLED=1 python eval/retrieval_eval.py run   # 对比重排
"""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from retrieval.hybrid_search import hybrid_search  # noqa: E402
from retrieval.keyword_search import keyword_search  # noqa: E402
from retrieval.query_parser import parse_query  # noqa: E402
from retrieval.vector_search import vector_search  # noqa: E402

CASES = os.path.join(ROOT, "eval", "datasets/rag_cases.jsonl")
POOL = os.path.join(ROOT, "eval", "pool.md")
K = 5


def load():
    with open(CASES, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def pool():
    lines = []
    for c in load():
        p = parse_query(c["query"])
        kw = keyword_search(query=p["query"], category=None, limit=10, min_importance=None,
                            start_ts=p["start_ts"], end_ts=p["end_ts"])
        vec = vector_search(query=p["query"], top_k=10,
                            start_ts=p["start_ts"], end_ts=p["end_ts"])
        merged = {}
        for item in kw + vec:
            merged.setdefault(item.get("news_id"), item.get("title"))
        lines.append(f"\n## {c['id']} {c['query']}\n")
        # 按 ID 排序，避免标注时受系统排名影响
        lines += [f"- {nid} | {title}" for nid, title in sorted(merged.items(), key=lambda x: str(x[0]))]
    with open(POOL, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"已生成 {POOL}")


def run():
    rows = []
    for c in load():
        rel = {str(i) for i in c["relevant_ids"]}
        if not rel:
            continue
        t0 = time.perf_counter()
        top = [str(r["news_id"]) for r in hybrid_search(c["query"], limit=K)]
        cost = time.perf_counter() - t0
        hits = len(rel & set(top))
        rr = next((1 / i for i, d in enumerate(top, 1) if d in rel), 0.0)
        rows.append((hits > 0, rr, hits / len(rel), hits / K, cost))
        print(f"{c['id']} hit={hits}/{len(rel)} rr={rr:.2f}  {c['query']}")
    if not rows:
        print("还没有标注 relevant_ids")
        return
    names = ["Hit@5", "MRR@5", "Recall@5", "Precision@5", "平均耗时(s)"]
    print(f"\nn={len(rows)}  RERANK_ENABLED={os.getenv('RERANK_ENABLED', '0')}")
    for name, col in zip(names, zip(*rows)):
        print(f"{name}: {sum(col) / len(col):.3f}")


if __name__ == "__main__":
    {"pool": pool, "run": run}[sys.argv[1] if len(sys.argv) > 1 else "run"]()