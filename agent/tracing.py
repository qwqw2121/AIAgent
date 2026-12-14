'''
1. 创建一个名为 news-agent 的根 Span。
2. 通过 propagate_attributes 设置 Trace 名称、Session ID 和 Tag。
3. 创建 Langfuse 的 LangChain CallbackHandler。
'''
from contextlib import contextmanager
from langfuse import get_client, propagate_attributes
from langfuse.langchain import CallbackHandler


@contextmanager
def trace_request(question: str, session_id: str, entry: str):
    """一次提问对应一条 trace"""
    with get_client().start_as_current_observation(
        as_type="span", name="news-agent", input=question
    ) as root:
        with propagate_attributes(
            trace_name="news-agent", session_id=session_id, tags=[entry]
        ):
            yield root, CallbackHandler()


def finish_trace(root, answer: str, stop_reason: str):
    failed = stop_reason.startswith("error") or stop_reason in ("request_timeout", "recursion_limit")
    root.update(
        output=answer,
        metadata={"stop_reason": stop_reason},
        level="ERROR" if failed else "DEFAULT",
    )
    root.score_trace(name="stop_reason", value=stop_reason, data_type="CATEGORICAL")