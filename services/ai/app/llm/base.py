"""Provider-neutral chat model interface.

Callers depend on this module only. Ollama is the default implementation; a hosted
free-tier API can be added later as another class without touching the endpoints.
"""

from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Message:
    role: str  # "system" | "user" | "assistant"
    content: str


@dataclass(frozen=True)
class GenerationOptions:
    max_tokens: int
    temperature: float = 0.3


@dataclass(frozen=True)
class Token:
    text: str


@dataclass(frozen=True)
class Done:
    """Final item of a stream. Values are None when the provider did not report them."""

    stats: dict[str, int | float | None]


StreamItem = Token | Done


class LLMError(Exception):
    """A failure whose message is safe to show to end users. Never put internals in it."""


class ChatModel(Protocol):
    def stream(
        self, messages: Sequence[Message], options: GenerationOptions
    ) -> AsyncIterator[StreamItem]:
        """Yield Token items, then exactly one Done. Raise LLMError on failure."""
        ...
