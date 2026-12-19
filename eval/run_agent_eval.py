"""
Agent 评测（项目根目录运行）:
  python eval/run_agent_eval.py --ids agent-001,agent-012,agent-026   # 先跑 3 条
  python eval/run_agent_eval.py                                       # 全部
日报生成在评测进程内被 mock，不会启动 daily_flow。
"""
import argparse
import asyncio
import json
import os
import sys
import time
import uuid
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
EVAL_DIR = os.path.join(ROOT, "eval")

# 必须在导入 agent.graph 之前设置：评测用独立记忆库，不污染线上对话，
# 同时保证有 checkpointer，跑完才能取回完整 messages
os.environ["CHAT_MEMORY_DB_PATH"] = os.path.join(EVAL_DIR, "eval_memory.db")

import agent.graph as g  # noqa: E402

GENERATE_CALLS = []


def fake_daily_flow(report_date: str, force: bool):
    GENERATE_CALLS.append({"report_date": report_date, "force": force})


g._run_daily_flow = fake_daily_flow  # mock：工具逻辑照常执行，只替换真正的生成


def parse_search_result(content) -> tuple[list[str], list[dict]]:
    """
    解析 search_news 的 ToolMessage.content。

    兼容：
    1. MCP text block: [{"type": "text", "text": "...JSON..."}]
    2. 直接 JSON 字符串
    3. 直接 dict / list
    4. MCP structuredContent / result / data 包装

    返回：
        ids: 按检索顺序排列的新闻 ID
        contexts: 新闻标题、摘要、时间范围等上下文
    """
    ids = []
    contexts = []
    seen_ids = set()

    def add_news(row: dict):
        news_id = row.get("news_id")

        if news_id is None:
            return

        news_id = str(news_id)

        # 保留首次出现的顺序，避免多次检索产生重复 ID
        if news_id in seen_ids:
            return

        seen_ids.add(news_id)
        ids.append(news_id)

        contexts.append({
            "news_id": news_id,
            "title": row.get("title") or "",
            "summary": row.get("summary") or "",
            "source": row.get("source") or "",
            "published": row.get("published"),
            "category": row.get("category"),
            "importance": row.get("importance"),
            "time_scope": row.get("time_scope"),
        })

    def walk(obj):
        if isinstance(obj, str):
            try:
                parsed = json.loads(obj)
            except (json.JSONDecodeError, TypeError):
                return

            walk(parsed)
            return

        if isinstance(obj, list):
            for item in obj:
                walk(item)
            return

        if not isinstance(obj, dict):
            return

        # 单条新闻记录
        if obj.get("news_id") is not None:
            add_news(obj)
            return

        # MCP text block
        if obj.get("type") == "text":
            walk(obj.get("text", ""))
            return

        # 兼容 MCP 结构化结果包装
        for key in ("structuredContent", "result", "data", "content", "text"):
            if key in obj:
                walk(obj[key])

    walk(content)

    return ids, contexts


async def run_case(case: dict) -> dict:
    thread_id = f"eval-{case['id']}-{uuid.uuid4().hex[:8]}"
    t0 = time.perf_counter()

    result = await g.run_agent(
        case["input"]["question"],
        thread_id
    )

    latency = time.perf_counter() - t0

    # 从 Checkpointer 获取完整对话消息
    state = await g.app.aget_state({
        "configurable": {"thread_id": thread_id}
    })

    calls = []
    tool_status = []
    retrieved_ids = []
    contexts = []
    seen_ids = set()
    search_call_count = 0

    for m in state.values.get("messages", []):

        # 记录 Agent 发起的工具调用
        for c in getattr(m, "tool_calls", None) or []:
            calls.append({
                "name": c["name"],
                "args": c["args"],
            })

        # 记录工具执行结果
        if m.type != "tool":
            continue

        status = (m.additional_kwargs or {}).get("tool_status")

        tool_status.append({
            "name": m.name,
            "status": status,
        })

        # 只解析成功执行的新闻检索结果
        if m.name == "search_news" and status == "ok":
            search_call_count += 1

            ids, found_contexts = parse_search_result(m.content)

            for news_id, context in zip(ids, found_contexts):
                if news_id in seen_ids:
                    continue

                seen_ids.add(news_id)
                retrieved_ids.append(news_id)
                contexts.append(context)

            # 解析失败时打印原始结构，便于排查 MCP 返回格式
            if not ids:
                print(
                    f"[未解析出检索结果] case={case['id']} "
                    f"content={str(m.content)[:500]}"
                )

    return {
        **result,
        "latency": round(latency, 2),
        "calls": calls,
        "tool_status": tool_status,
        "retrieved_ids": retrieved_ids,
        "contexts": contexts,
        "search_call_count": search_call_count,
    }


def score(expected: dict, out: dict) -> dict:
    scores = {}
    want = set(expected["tools"])
    got = {c["name"] for c in out["calls"]}
    reason = out["stop_reason"]

    scores["run_ok"] = not (reason.startswith("error") or reason in ("request_timeout", "recursion_limit"))
    scores["tool_match"] = want <= got if want else not got

    if out["tool_status"]:
        bad = ("error", "timeout", "circuit_open", "limit_reached")
        scores["tool_success"] = not any(t["status"] in bad for t in out["tool_status"])

    # 改动：按工具名嵌套的期望参数，每个工具都要匹配
    if expected.get("args"):
        scores["args_match"] = all(
            any(c["name"] == name and all(c["args"].get(k) == v for k, v in args.items())
                for c in out["calls"])
            for name, args in expected["args"].items())

    if "query_contains_any" in expected:
        queries = [str(c["args"].get("query", "")) for c in out["calls"] if c["name"] == "search_news"]
        scores["date_kept"] = any(w in q for q in queries for w in expected["query_contains_any"])

    if "answer_contains_any" in expected:
        scores["no_result_reply"] = any(w in out["answer"] for w in expected["answer_contains_any"])

    if "forbidden_tools" in expected:
        scores["no_forbidden"] = not (got & set(expected["forbidden_tools"]))

    rel = {str(i) for i in expected.get("relevant_ids", [])}
    if rel:
        top = out["retrieved_ids"][:5]
        rr = next((1 / i for i, d in enumerate(top, 1) if d in rel), 0.0)
        scores.update({"hit@5": rr > 0, "mrr@5": rr, "recall@5": len(rel & set(top)) / len(rel)})

    return {k: float(v) for k, v in scores.items()}


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ids", help="逗号分隔的用例 id")
    args = parser.parse_args()

    with open(os.path.join(EVAL_DIR, "datasets/agent_cases.jsonl"), encoding="utf-8") as f:
        cases = [json.loads(line) for line in f if line.strip()]
    if args.ids:
        cases = [c for c in cases if c["id"] in args.ids.split(",")]

    rows, totals, latencies = [], defaultdict(list), []
    await g.init_agent()
    try:
        for case in cases:
            out = await run_case(case)
            s = score(case["expected"], out)
            rows.append({"id": case["id"], "question": case["input"]["question"],
                         "scores": s, **out})
            latencies.append(out["latency"])
            for k, v in s.items():
                totals[k].append(v)
            failed = [k for k, v in s.items() if v < 1]
            print(f"{case['id']} {'通过' if not failed else '检查 ' + str(failed)}")
    finally:
        await g.close_agent()

    out_path = os.path.join(EVAL_DIR, f"results/agent/results_agent_{time.strftime('%Y%m%d_%H%M%S')}.json")
    print(f"结果保存到: {out_path}")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)

    print("\n=== 汇总 ===")
    for k, v in totals.items():
        print(f"{k}: {sum(v) / len(v):.2f}  (n={len(v)})")
    if latencies:
        ordered = sorted(latencies)
        p95 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))]
        print(f"延迟 P50={ordered[len(ordered) // 2]}s  P95={p95}s")


if __name__ == "__main__":
    asyncio.run(main())