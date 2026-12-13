import os
from typing import Any, Optional

from dotenv import load_dotenv
from openai import APIConnectionError, APIStatusError, OpenAI


class ProviderError(RuntimeError):
    pass


_client: Optional[OpenAI] = None


def _get_client() -> OpenAI:
    global _client

    if _client is None:
        load_dotenv()

        api_key = os.getenv("AGENT_API")
        base_url = os.getenv("BASE_URL")

        if not api_key or not api_key.strip():
            raise ProviderError("AGENT_API environment variable is not set")

        if not base_url or not base_url.strip():
            raise ProviderError("BASE_URL environment variable is not set")

        _client = OpenAI(
            api_key=api_key,
            base_url=base_url,
        )

    return _client


def chat_completion(
    messages: list[dict],
    model: str,
    tools: list[dict] | None = None,
) -> Any:
    client = _get_client()

    # Не передаем пустой список [], иначе некоторые API ругаются
    tools_payload = tools if tools else None

    try:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            tools=tools_payload,
        )
    except APIConnectionError as exc:
        raise ProviderError("Failed to connect to provider") from exc
    except APIStatusError as exc:
        raise ProviderError(
            f"Provider returned HTTP error {exc.status_code}: {exc.message}"
        ) from exc

    if not response.choices:
        raise ProviderError("Provider returned no choices")

    message = response.choices[0].message
    has_content = bool(message.content and message.content.strip())
    has_tools = bool(getattr(message, "tool_calls", None))

    # Ошибка только если модель не вернула НИ текста, НИ вызова инструментов
    if not has_content and not has_tools:
        raise ProviderError("Provider returned empty response content and no tool calls")

    return response
