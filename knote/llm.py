"""OpenAI-compatible chat client with streaming (SSE) support."""
from __future__ import annotations

import json
from typing import AsyncIterator

import httpx

from .config import Config


class LLMError(Exception):
    pass


class LLMClient:
    def __init__(self, config: Config) -> None:
        self.model = config.llm.get("model") or "gpt-4o-mini"
        self.base_url = (config.llm.get("base_url") or "https://api.openai.com/v1").rstrip("/")
        self.api_key = config.llm.get("api_key")

    @property
    def ready(self) -> bool:
        return bool(self.api_key)

    async def stream_chat(
        self,
        messages: list[dict],
        temperature: float = 0.4,
    ) -> AsyncIterator[str]:
        """Yield text chunks from a streaming chat completion."""
        if not self.ready:
            raise LLMError("LLM 未配置：请在配置中设置 api_key（或环境变量 KNOTE_API_KEY）")

        url = f"{self.base_url}/chat/completions"
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "temperature": temperature,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=10.0)) as client:
            try:
                async with client.stream("POST", url, json=payload, headers=headers) as resp:
                    if resp.status_code != 200:
                        body = (await resp.aread()).decode("utf-8", "replace")[:500]
                        raise LLMError(f"LLM 请求失败 ({resp.status_code}): {body}")
                    async for line in resp.aiter_lines():
                        if not line or not line.startswith("data:"):
                            continue
                        data = line[len("data:"):].strip()
                        if data == "[DONE]":
                            break
                        try:
                            obj = json.loads(data)
                        except json.JSONDecodeError:
                            continue
                        delta = obj.get("choices", [{}])[0].get("delta", {})
                        content = delta.get("content")
                        if content:
                            yield content
            except httpx.HTTPError as exc:
                raise LLMError(f"LLM 连接错误: {exc}") from exc
