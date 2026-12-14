import json
from langfuse import get_client, Evaluation

langfuse = get_client()
NAME = "ai-news-eval-v1"

def upload():
    langfuse.create_dataset(name=NAME)
    with open("eval/cases.jsonl", encoding="utf-8") as f:
        for line in f:
            c = json.loads(line)
            langfuse.create_dataset_item(
                dataset_name=NAME, id=c["id"], input=c["input"],
                expected_output=c["expected"], metadata=c["metadata"])

def task(*, item, **kwargs):
    # 换成你的 Agent 入口，返回 {"tools": [...], "retrieved_ids": [...], "answer": "..."}
    # return run_agent(item.input["question"])

def tool_match(*, output, expected_output, **kwargs):
    ok = set(output["tools"]) == set(expected_output["tools"])
    return Evaluation(name="tool_match", value=float(ok))

def retrieval(*, output, expected_output, **kwargs):
    rel = set(expected_output.get("relevant_ids", []))
    if not rel:
        return []
    top = output["retrieved_ids"][:5]
    rr = next((1 / i for i, d in enumerate(top, 1) if d in rel), 0.0)
    return [Evaluation(name="hit@5", value=float(rr > 0)),
            Evaluation(name="mrr@5", value=rr)]

if __name__ == "__main__":
    upload()
    result = langfuse.get_dataset(NAME).run_experiment(
        name="baseline", task=task,
        evaluators=[tool_match, retrieval], max_concurrency=1)
    print(result.format())
    langfuse.flush()