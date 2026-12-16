from __future__ import annotations

import asyncio
import json
import math
from pathlib import Path
from dataclasses import dataclass
from typing import Any

import httpx

from . import config


_transport: httpx.AsyncBaseTransport | None = None
PROMPT_VERSION = "prooftrail-legal-analysis-v1"


class LLMProviderError(RuntimeError):
    pass


@dataclass(frozen=True)
class ProviderSettings:
    name: str
    base_url: str
    api_key: str
    model: str


@dataclass(frozen=True)
class ChatResult:
    content: dict[str, Any]
    provider: str
    model: str
    used_fallback: bool
    input_tokens: int | None
    output_tokens: int | None
    estimated_cost_usd: float | None


def _primary() -> ProviderSettings:
    return ProviderSettings(config.LLM_PROVIDER, config.LLM_BASE_URL, config.LLM_API_KEY, config.LLM_MODEL)


def _fallback() -> ProviderSettings | None:
    if config.LLM_FALLBACK_BASE_URL and config.LLM_FALLBACK_API_KEY and config.LLM_FALLBACK_MODEL:
        return ProviderSettings("configured-fallback", config.LLM_FALLBACK_BASE_URL, config.LLM_FALLBACK_API_KEY, config.LLM_FALLBACK_MODEL)
    return None


def _cost_estimate(input_tokens: int | None, output_tokens: int | None) -> float | None:
    try:
        input_rate = float(config.LLM_INPUT_COST_PER_1K_USD)
        output_rate = float(config.LLM_OUTPUT_COST_PER_1K_USD)
    except (TypeError, ValueError):
        return None
    if not all(math.isfinite(rate) and rate >= 0 for rate in (input_rate, output_rate)):
        return None
    if input_tokens is None or output_tokens is None:
        return None
    return round(input_tokens * input_rate / 1000 + output_tokens * output_rate / 1000, 6)


async def _post(settings: ProviderSettings, endpoint: str, payload: dict[str, object], *, max_attempts: int = 3) -> dict[str, Any]:
    last_error = "The configured model provider could not complete the request."
    max_attempts = max(1, min(max_attempts, 3))
    for attempt in range(max_attempts):
        try:
            async with httpx.AsyncClient(
                timeout=config.LLM_TIMEOUT_SECONDS,
                transport=_transport,
            ) as client:
                response = await client.post(
                    f"{settings.base_url}/{endpoint.lstrip('/')}",
                    headers={
                        "Authorization": f"Bearer {settings.api_key}",
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                    },
                    json=payload,
                )
        except httpx.TimeoutException as error:
            last_error = "The configured model provider timed out."
            if attempt < max_attempts - 1:
                await asyncio.sleep(0.2 * (attempt + 1))
                continue
            raise LLMProviderError(last_error) from error
        except httpx.RequestError as error:
            last_error = "The configured model provider could not be reached."
            if attempt < max_attempts - 1:
                await asyncio.sleep(0.2 * (attempt + 1))
                continue
            raise LLMProviderError(last_error) from error
        if response.status_code == 429 or response.status_code >= 500:
            last_error = f"The configured model provider returned HTTP {response.status_code}."
            if attempt < 2:
                await asyncio.sleep(0.2 * (attempt + 1))
                continue
        elif not response.is_success:
            raise LLMProviderError(f"The configured model provider rejected the request with HTTP {response.status_code}.")
        else:
            try:
                result = response.json()
            except ValueError as error:
                raise LLMProviderError("The configured model provider returned invalid JSON.") from error
            if not isinstance(result, dict):
                raise LLMProviderError("The configured model provider returned an invalid response.")
            return result
    raise LLMProviderError(last_error)


def _message_json(response: dict[str, Any]) -> dict[str, Any]:
    choices = response.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise LLMProviderError("The configured model provider returned no answer.")
    message = choices[0].get("message")
    if not isinstance(message, dict) or not isinstance(message.get("content"), str):
        raise LLMProviderError("The configured model provider returned an unsupported answer format.")
    raw = message["content"].strip()
    if raw.startswith("```"):
        raw = raw.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as error:
        raise LLMProviderError("The model answer was not valid JSON. Retry the analysis.") from error
    if not isinstance(value, dict):
        raise LLMProviderError("The model answer did not contain a JSON object.")
    return value


def _usage(response: dict[str, Any]) -> tuple[int | None, int | None]:
    usage = response.get("usage")
    if not isinstance(usage, dict):
        return None, None
    try:
        prompt_tokens = int(usage["prompt_tokens"])
        completion_tokens = int(usage["completion_tokens"])
        return max(0, prompt_tokens), max(0, completion_tokens)
    except (KeyError, TypeError, ValueError):
        return None, None


def _embedding_tokens(response: dict[str, Any]) -> int | None:
    usage = response.get("usage")
    if not isinstance(usage, dict):
        return None
    try:
        return max(0, int(usage.get("prompt_tokens", usage.get("total_tokens"))))
    except (TypeError, ValueError):
        return None


def embedding_cost_estimate(input_tokens: int | None) -> float | None:
    return _cost_estimate(input_tokens, 0) if input_tokens is not None else None


async def chat_json(
    system_prompt: str,
    user_prompt: str,
    *,
    max_output_tokens: int | None = None,
    allow_fallback: bool = True,
    max_attempts: int = 3,
) -> ChatResult:
    if not config.llm_configured():
        raise LLMProviderError("Configure an LLM base URL, API key, and model in the backend environment first.")
    settings = _primary()
    payload: dict[str, object] = {
        "model": settings.model,
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    if max_output_tokens is not None:
        payload["max_tokens"] = max(1, min(max_output_tokens, 2000))
    used_fallback = False
    try:
        response = await _post(settings, "chat/completions", payload, max_attempts=max_attempts)
    except LLMProviderError:
        fallback = _fallback()
        if fallback is None or not allow_fallback:
            raise
        settings = fallback
        payload["model"] = settings.model
        response = await _post(settings, "chat/completions", payload, max_attempts=max_attempts)
        used_fallback = True
    input_tokens, output_tokens = _usage(response)
    return ChatResult(
        content=_message_json(response),
        provider=settings.name,
        model=settings.model,
        used_fallback=used_fallback,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        estimated_cost_usd=_cost_estimate(input_tokens, output_tokens),
    )


async def embed_texts(texts: list[str]) -> tuple[list[list[float]], int | None]:
    if not config.embeddings_configured():
        raise LLMProviderError("Configure an embedding model before requesting semantic vectors.")
    if not texts:
        return [], 0
    settings = _primary()
    result = await _post(
        settings,
        "embeddings",
        {"model": config.LLM_EMBEDDING_MODEL, "input": texts},
    )
    data = result.get("data")
    if not isinstance(data, list) or len(data) != len(texts):
        raise LLMProviderError("The configured provider returned an invalid embedding list.")
    vectors: list[list[float]] = []
    try:
        ordered = sorted(data, key=lambda item: int(item["index"]))
        for item in ordered:
            vector = [float(value) for value in item["embedding"]]
            if not vector or not all(math.isfinite(value) for value in vector):
                raise ValueError("Invalid vector")
            vectors.append(vector)
    except (KeyError, TypeError, ValueError) as error:
        raise LLMProviderError("The configured provider returned malformed embeddings.") from error
    input_tokens = _embedding_tokens(result)
    return vectors, input_tokens


async def transcribe_audio(filename: str, content: bytes, media_type: str) -> tuple[str, str, str]:
    """Send audio only after the caller has obtained explicit user consent."""
    if not config.transcription_configured():
        raise LLMProviderError("Audio transcription is not configured. Set the backend transcription model, provider URL, and key.")
    settings = _primary()
    try:
        async with httpx.AsyncClient(timeout=config.LLM_TIMEOUT_SECONDS, transport=_transport) as client:
            response = await client.post(
                f"{settings.base_url}/audio/transcriptions",
                headers={"Authorization": f"Bearer {settings.api_key}", "Accept": "application/json"},
                data={"model": config.TRANSCRIPTION_MODEL},
                files={"file": (Path(filename).name, content, media_type)},
            )
    except httpx.TimeoutException as error:
        raise LLMProviderError("The transcription provider timed out.") from error
    except httpx.RequestError as error:
        raise LLMProviderError("The transcription provider could not be reached.") from error
    if not response.is_success:
        raise LLMProviderError(f"The transcription provider returned HTTP {response.status_code}.")
    try:
        payload = response.json()
    except ValueError as error:
        raise LLMProviderError("The transcription provider returned invalid JSON.") from error
    text = payload.get("text") if isinstance(payload, dict) else None
    if not isinstance(text, str) or not text.strip():
        raise LLMProviderError("The transcription provider returned no transcript.")
    return text, settings.name, config.TRANSCRIPTION_MODEL
