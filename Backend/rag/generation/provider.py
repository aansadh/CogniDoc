import json

import httpx


class ModelProviderError(RuntimeError):
    pass


class OpenAICompatibleChatModel:
    """Small async chat-completion adapter for OpenAI-compatible endpoints."""

    def __init__(self, *, api_url: str, api_key: str, model_name: str, timeout_seconds: float = 60.0):
        self.api_url = api_url
        self.api_key = api_key
        self.model_name = model_name
        self.timeout_seconds = timeout_seconds
        self._client = httpx.AsyncClient(timeout=timeout_seconds)
        if not model_name:
            raise ValueError("Chat model name must be configured")

    async def complete_json(self, messages: list[dict[str, str]]) -> tuple[dict, dict]:
        if not self.api_url:
            raise ModelProviderError("Chat API URL has not been configured")
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "model": self.model_name,
            "messages": messages,
            "temperature": 0,
            "response_format": {"type": "json_object"},
        }
        try:
            response = await self._client.post(self.api_url, headers=headers, json=payload)
            response.raise_for_status()
            result = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ModelProviderError("Chat model request failed") from exc
        try:
            content = result["choices"][0]["message"]["content"]
            parsed = json.loads(content)
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise ModelProviderError("Chat model returned invalid JSON content") from exc
        if not isinstance(parsed, dict):
            raise ModelProviderError("Chat model JSON response must be an object")
        usage = result.get("usage") or {}
        return parsed, usage

    async def close(self) -> None:
        await self._client.aclose()
