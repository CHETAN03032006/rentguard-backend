from utils.aws_clients import bedrock
from config import get_settings


def ask_claude(prompt: str, system: str | None = None) -> str:
    s = get_settings()
    kwargs = {
        "modelId": s.BEDROCK_MODEL_ID,
        "messages": [{"role": "user", "content": [{"text": prompt}]}],
        "inferenceConfig": {
            "maxTokens": max(s.BEDROCK_MAX_TOKENS,8192),
            "temperature": s.BEDROCK_TEMPERATURE,
        },
    }
    if system:
        kwargs["system"] = [{"text": system}]
    r = bedrock().converse(**kwargs)
    return r["output"]["message"]["content"][0]["text"]
