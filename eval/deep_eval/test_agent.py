import os

import deepeval
import pytest
from deepeval import assert_test
from deepeval.metrics import (
    AnswerRelevancyMetric,
    FaithfulnessMetric,
    ToolCorrectnessMetric,
)

from eval.deep_eval.adapter import build_case
from eval.deep_eval.judge import Judge

# (问题, 期望工具, 期望参数；None 表示不检查参数)
CASES = [
    ("2026年10月有哪些 AI Agent 新闻？", ["search_news"], None),
    ("RAG 有什么进展？", ["search_news"], None),
    ("给我看2026年10月10日的日报", ["get_daily_report"],
     {"report_date": "2026-10-10"}),
]

judge = Judge()


@deepeval.log_hyperparameters
def hyperparameters():
    return {
        "agent_model": os.getenv("LLM_MODEL"),
        "eval_model": os.getenv("EVAL_MODEL"),
    }


@pytest.mark.parametrize("question,tools,expected_args", CASES)
def test_agent(question, tools, expected_args):
    case = build_case(question, tools)

    metrics = [
        ToolCorrectnessMetric(model=judge),
        AnswerRelevancyMetric(threshold=0.7, model=judge),
    ]
    if case.retrieval_context:
        metrics.append(FaithfulnessMetric(threshold=0.7, model=judge))

    assert_test(case, metrics)

    # 参数用确定性断言检查
    if expected_args:
        assert any(
            t.name == tools[0] and
            all(t.input_parameters.get(k) == v for k, v in expected_args.items())
            for t in case.tools_called
        ), f"工具参数不符: {[t.input_parameters for t in case.tools_called]}"