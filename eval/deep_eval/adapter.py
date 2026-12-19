import asyncio
import os
import tempfile
from uuid import uuid4

from deepeval.test_case import LLMTestCase, ToolCall
from langchain_core.messages import AIMessage, ToolMessage

from agent import graph

TRACE_IDS = {}  # 问题 -> trace_id，上传分数时用


async def _fake_report(report_date, force=False):
    # 评测时不真正生成日报
    return graph._status_json("pending", f"{report_date} 的日报正在生成中。")

graph.trigger_report_generation = _fake_report


async def _run(question):
    # 用临时库，不污染正式对话记录
    os.environ["CHAT_MEMORY_DB_PATH"] = os.path.join(tempfile.gettempdir(), "eval_memory.db")
    await graph.init_agent()
    try:
        thread_id = f"eval-{uuid4().hex}"
        result = await graph.run_agent(question, thread_id)

        reason = result["stop_reason"]
        if reason.startswith("error:") or reason in ("request_timeout", "recursion_limit"):
            raise RuntimeError(f"Agent 运行失败: {reason}")

        # 完整消息从 checkpointer 里取
        state = await graph.app.aget_state({"configurable": {"thread_id": thread_id}})
        return result, state.values["messages"]          # 改动
    finally:
        # 不调用 close_agent()，它会关掉 Langfuse，影响后续用例
        if graph._exit_stack:
            await graph._exit_stack.aclose()
            graph._exit_stack = None
        if graph._checkpointer_conn:
            await graph._checkpointer_conn.close()
            graph._checkpointer_conn = None

async def build_case_async(question, expected_tools):
    result, msgs = await _run(question)
    called = [ToolCall(name=c["name"], input_parameters=c["args"])
              for m in msgs if isinstance(m, AIMessage) for c in m.tool_calls]
    context = [graph._text(m.content) for m in msgs if isinstance(m, ToolMessage)]
    return result, called, context

def build_case(question, expected_tools):
    result, msgs = asyncio.run(_run(question))           # 改动
    TRACE_IDS[question] = result.get("trace_id")         # 改动

    called = [ToolCall(name=c["name"], input_parameters=c["args"])
              for m in msgs if isinstance(m, AIMessage)
              for c in m.tool_calls]
    context = [graph._text(m.content) for m in msgs if isinstance(m, ToolMessage)]
    print(f"\n问题: {question}\n工具: {[(t.name, t.input_parameters) for t in called]}")
    print(f"trace_id: {TRACE_IDS[question]}")

    return LLMTestCase(
        input=question,
        actual_output=result["answer"],                  # 改动
        tools_called=called,
        expected_tools=[ToolCall(name=n) for n in expected_tools],
        retrieval_context=context,
    )