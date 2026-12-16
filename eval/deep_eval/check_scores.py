import os
from dotenv import load_dotenv
from langfuse import get_client

# 加载项目根目录 .env
load_dotenv()

langfuse = get_client()

result = langfuse.api.score_v2.get(
    page=1,
    limit=20,
)

for score in result.data:
    if score.name in (
        "AnswerRelevancyMetric",
        "FaithfulnessMetric",
    ):
        print({
            "name": score.name,
            "value": score.value,
            "trace_id": score.trace_id,
            "metadata": score.metadata,
            "comment": score.comment,
        })