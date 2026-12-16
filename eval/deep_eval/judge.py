'''2. 配置评委模型'''

import os

from dotenv import load_dotenv
from openai import OpenAI, AsyncOpenAI
from deepeval.models import DeepEvalBaseLLM

load_dotenv()  # 读取 .env，已 export 的环境变量优先

DEFAULT_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"


class Judge(DeepEvalBaseLLM):
    def __init__(self, name=None):
        self.name = name or os.environ["EVAL_MODEL"]  # 没配置就直接报错
        cfg = dict(
            api_key=os.environ["LLM_API_KEY"],
            base_url=os.getenv("LLM_BASE_URL", DEFAULT_BASE_URL),
        )
        self.client = OpenAI(**cfg)
        self.aclient = AsyncOpenAI(**cfg)

    def load_model(self):
        return self.client

    def get_model_name(self):
        return self.name

    def _args(self, prompt, schema):
        args = dict(model=self.name, temperature=0,
                    messages=[{"role": "user", "content": prompt}])
        if schema:
            args["response_format"] = {"type": "json_object"}
            args["messages"][0]["content"] += "\n只返回 JSON。"
        return args

    def _parse(self, resp, schema):
        text = resp.choices[0].message.content
        return schema.model_validate_json(text) if schema else text

    def generate(self, prompt, schema=None):
        resp = self.client.chat.completions.create(**self._args(prompt, schema))
        return self._parse(resp, schema)

    async def a_generate(self, prompt, schema=None):
        resp = await self.aclient.chat.completions.create(**self._args(prompt, schema))
        return self._parse(resp, schema)