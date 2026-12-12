
from dotenv import load_dotenv
from langfuse import get_client

load_dotenv()

langfuse = get_client()

# 创建一条测试 Trace
with langfuse.start_as_current_observation(
    as_type="span",
    name="langfuse-connection-test",
    input={"question": "测试 Langfuse 是否正常"}
) as span:

    # 模拟一次模型调用
    with langfuse.start_as_current_observation(
        as_type="generation",
        name="test-llm",
        model="test-model",
        input={"prompt": "你好"}
    ) as generation:
        generation.update(
            output="你好，Langfuse 接入成功！"
        )

    span.update(
        output={"answer": "Langfuse 接入成功！"}
    )

# 确保数据发送
langfuse.flush()

print("Langfuse 测试完成")
