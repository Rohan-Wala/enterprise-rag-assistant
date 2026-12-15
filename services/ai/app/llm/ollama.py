import json
import logging
import time
from collections.abc import AsyncIterator, Sequence
from typing import Any

import httpx

from .base import Done, GenerationOptions, LLMError, Message, StreamItem, Token

logger = logging.getLogger(__name__)


class OllamaChatModel:
    """Streams chat completions from Ollama's /api/chat (newline-delimited JSON)."""

    def __init__(
        self,
        base_url: str,
        model: str,
        num_ctx: int,
        timeout_seconds: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url
        self._model = model
        self._num_ctx = num_ctx
        self._timeout_seconds = timeout_seconds
        self._transport = transport  # injectable so tests need no running Ollama

    async def stream(
        self, messages: Sequence[Message], options: GenerationOptions
    ) -> AsyncIterator[StreamItem]:
        payload = {
            "model": self._model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": True,
            "options": {
                "num_ctx": self._num_ctx,
                "num_predict": options.max_tokens,
                "temperature": options.temperature,
            },
        }
        # The read timeout applies to each chunk. The first chunk is the slow one on a CPU,
        # because it waits for model loading and prompt processing.
        timeout = httpx.Timeout(connect=5.0, read=self._timeout_seconds, write=10.0, pool=5.0)
        started = time.perf_counter()
        first_token_at: float | None = None

        try:
            async with httpx.AsyncClient(
                base_url=self._base_url, timeout=timeout, transport=self._transport
            ) as client:
                async with client.stream("POST", "/api/chat", json=payload) as response:
                    if response.status_code != 200:
                        raise await self._error_from(response)

                    async for line in response.aiter_lines():
                        if not line:
                            continue
                        chunk = json.loads(line)
                        if "error" in chunk:
                            logger.warning("Ollama reported an error: %s", chunk["error"])
                            raise LLMError("The model reported an error while generating.")

                        text = chunk.get("message", {}).get("content", "")
                        if text:
                            if first_token_at is None:
                                first_token_at = time.perf_counter()
                            yield Token(text)

                        if chunk.get("done"):
                            yield Done(self._stats(chunk, started, first_token_at))
                            return

            raise LLMError("The model stopped before finishing its reply.")
        except LLMError:
            raise
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            logger.warning("Cannot connect to Ollama: %s", exc)
            raise LLMError("Cannot reach the model server. Is Ollama running?") from exc
        except httpx.TimeoutException as exc:
            logger.warning("Ollama timed out: %s", exc)
            raise LLMError(
                "The model took too long to respond. Try a shorter message or a smaller model."
            ) from exc
        except httpx.HTTPError as exc:
            logger.warning("Ollama connection failed: %s", exc)
            raise LLMError("The connection to the model server was interrupted.") from exc
        except json.JSONDecodeError as exc:
            logger.warning("Unreadable response from Ollama: %s", exc)
            raise LLMError("Received an unreadable response from the model server.") from exc

    async def _error_from(self, response: httpx.Response) -> LLMError:
        body = (await response.aread()).decode("utf-8", errors="replace")
        logger.warning("Ollama returned HTTP %s: %s", response.status_code, body[:300])
        if response.status_code == 404 and "not found" in body.lower():
            return LLMError(f"Model {self._model} is not installed. Run: make pull-model")
        return LLMError(f"The model server returned an error (HTTP {response.status_code}).")

    @staticmethod
    def _stats(
        chunk: dict[str, Any], started: float, first_token_at: float | None
    ) -> dict[str, int | float | None]:
        eval_count = chunk.get("eval_count")
        eval_duration = chunk.get("eval_duration")  # nanoseconds
        load_duration = chunk.get("load_duration")  # nanoseconds
        tokens_per_second = (
            round(eval_count / (eval_duration / 1e9), 1) if eval_count and eval_duration else None
        )
        return {
            "ttft_ms": round((first_token_at - started) * 1000) if first_token_at else None,
            "total_ms": round((time.perf_counter() - started) * 1000),
            "load_ms": round(load_duration / 1e6) if load_duration is not None else None,
            "prompt_tokens": chunk.get("prompt_eval_count"),
            "completion_tokens": eval_count,
            "tokens_per_second": tokens_per_second,
        }
