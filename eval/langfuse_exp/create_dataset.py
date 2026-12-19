import json
import os
from dotenv import load_dotenv
from langfuse import get_client

load_dotenv()

DATASET_NAME = "ai-news-agent-eval"
CASES_PATH = "eval/datasets/agent_cases.jsonl"
SELECT = {"agent-001", "agent-012", "agent-026"}   # 先 3 条；设为 None 则导入全部

langfuse = get_client()

try:
    langfuse.create_dataset(name=DATASET_NAME, description="AI News Agent 端到端评测集")
except Exception:
    pass  # 已存在

with open(CASES_PATH, encoding="utf-8") as f:
    cases = [json.loads(line) for line in f if line.strip()]

count = 0
for c in cases:
    if SELECT and c["id"] not in SELECT:
        continue
    exp = c["expected"]
    langfuse.create_dataset_item(
        dataset_name=DATASET_NAME,
        id=f"ai-news-{c['id']}",
        input={"question": c["input"]["question"]},
        expected_output={
            "expected_tools": exp["tools"],
            "expected_args": exp.get("args", {}),
            "query_contains_any": exp.get("query_contains_any"),
            "answer_contains_any": exp.get("answer_contains_any"),
        },
        metadata={"case_id": c["id"], **c.get("metadata", {})},
    )
    count += 1

langfuse.flush()
print(f"{DATASET_NAME}: 导入 {count} 条")

#python -m eval.langfuse_exp.create_dataset