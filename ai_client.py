import os
from openai import OpenAI


def create_client():
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        raise ValueError("未检测到 DEEPSEEK_API_KEY，请先配置环境变量")

    return OpenAI(
        api_key=api_key,
        base_url="https://api.deepseek.com",
    )