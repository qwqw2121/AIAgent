import os, subprocess
from dotenv import load_dotenv
from langfuse import get_client, Evaluation
from deepeval.metrics import AnswerRelevancyMetric, FaithfulnessMetric
from deepeval.test_case import LLMTestCase

from eval.deep_eval.adapter import build_case_async
from eval.deep_eval.test_agent import judge

load_dotenv()
lf = get_client()
DATASET = "ai-news-agent-eval"
RUN = os.environ["EVAL_RUN"]            # 例如 baseline_v1 / v2_rerank，必须唯一

def git(*a):
    return subprocess.check_output(["git", *a], text=True).strip()

# ---- task：跑 Agent，把评分需要的东西都放进 output ----
async def task(*, item, **kwargs):
    q = item.input["question"]
    result, called, context = await build_case_async(q, item.expected_output["expected_tools"])
    return {
        "answer": result["answer"],
        "tools_called": [{"name": t.name, "args": t.input_parameters} for t in called],
        "retrieval_context": context,
    }


def tool_match(*, output, expected_output, **kwargs):
    want = set(expected_output["expected_tools"])
    got = {c["name"] for c in output["tools_called"]}
    return Evaluation(name="tool_match", value=float(want <= got if want else not got))


def args_match(*, output, expected_output, **kwargs):
    expected_args = expected_output.get("expected_args")
    if not expected_args:
        return None
    ok = all(
        any(c["name"] == name and all(c["args"].get(k) == v for k, v in args.items())
            for c in output["tools_called"])
        for name, args in expected_args.items())
    return Evaluation(name="args_match", value=float(ok))


def date_kept(*, output, expected_output, **kwargs):
    words = expected_output.get("query_contains_any")
    if not words:
        return None
    queries = [str(c["args"].get("query", "")) for c in output["tools_called"]
               if c["name"] == "search_news"]
    return Evaluation(name="date_kept", value=float(any(w in q for q in queries for w in words)))


def no_result_reply(*, output, expected_output, **kwargs):
    words = expected_output.get("answer_contains_any")
    if not words:
        return None
    return Evaluation(name="no_result_reply", value=float(any(w in output["answer"] for w in words)))

# ---- item 级 evaluator：LLM 评委 ----
async def llm_judge(*, input, output, **kwargs):
    case = LLMTestCase(input=input["question"], actual_output=output["answer"],
                       retrieval_context=output["retrieval_context"])
    metrics = [AnswerRelevancyMetric(model=judge)]
    if case.retrieval_context:
        metrics.append(FaithfulnessMetric(model=judge))
    evals = []
    for m in metrics:
        await m.a_measure(case)
        evals.append(Evaluation(name=m.__class__.__name__, value=float(m.score), comment=m.reason))
    return evals

# ---- run 级 evaluator：整批均值，UI 里直接对比 ----
def run_avg(*, item_results, **kwargs):
    buckets = {}
    for r in item_results:
        for e in r.evaluations:
            if e.value is not None:
                buckets.setdefault(e.name, []).append(e.value)
    return [Evaluation(name=f"avg_{k}", value=sum(v) / len(v)) for k, v in buckets.items()]

dataset = lf.get_dataset(DATASET)
result = dataset.run_experiment(
    name="ai-news-agent",
    run_name=RUN,
    description=os.getenv("EVAL_DESC", ""),
    task=task,
    evaluators=[tool_match, args_match, date_kept, no_result_reply, llm_judge],
    run_evaluators=[run_avg],
    max_concurrency=1,                  # 重要：见下
    metadata={
        "git_commit": git("rev-parse", "--short", "HEAD"),
        "git_dirty": bool(git("status", "--porcelain", "--untracked-files=no")),
        **{k: os.getenv(k) for k in ("LLM_MODEL", "EVAL_MODEL", "LLM_EMBEDING",
                                     "RERANK_ENABLED", "RERANK_MODEL")},
    },
)
print(result.format())
lf.flush()

#python -m eval.langfuse_exp.run_experiment
# EVAL_RUN=smoke_3 EVAL_DESC="3 条冒烟测试" python -m eval.langfuse_exp.run_experiment