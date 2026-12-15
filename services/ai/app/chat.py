import json
import logging
from collections.abc import AsyncIterator
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StringConstraints, model_validator

from .config import Settings, get_settings
from .llm import ChatModel, GenerationOptions, LLMError, Message, Token
from .llm.ollama import OllamaChatModel
from .security import require_service_token

logger = logging.getLogger(__name__)

# The system prompt lives on the server. Clients can only send "user" and "assistant" turns,
# so nobody can inject instructions by claiming to be the system.
SYSTEM_PROMPT = (
    "You are a concise, helpful assistant. "
    "If you are not sure about something, say so instead of guessing."
)

MAX_MESSAGE_CHARS = 4000
MAX_MESSAGES = 40

router = APIRouter(prefix="/v1", tags=["chat"], dependencies=[Depends(require_service_token)])


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_MESSAGE_CHARS)
    ]


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=MAX_MESSAGES)
    max_tokens: int | None = Field(default=None, ge=1, le=1024)

    @model_validator(mode="after")
    def last_message_is_from_user(self) -> "ChatRequest":
        if self.messages[-1].role != "user":
            raise ValueError("The last message must be from the user")
        return self


def get_chat_model(settings: Settings = Depends(get_settings)) -> ChatModel:
    return OllamaChatModel(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
        num_ctx=settings.ollama_num_ctx,
        timeout_seconds=settings.ollama_request_timeout,
    )


def trim_history(messages: list[Message], max_chars: int) -> list[Message]:
    """Keep the most recent turns that fit the character budget (about 4 chars per token).

    Ollama silently truncates prompts that exceed num_ctx, so we trim on our side and
    keep the newest turns. The latest message is always kept.
    """
    kept: list[Message] = []
    used = 0
    for message in reversed(messages):
        if kept and used + len(message.content) > max_chars:
            break
        kept.append(message)
        used += len(message.content)
    kept.reverse()
    while len(kept) > 1 and kept[0].role != "user":
        kept.pop(0)  # a conversation should open with a user turn
    return kept


def sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


@router.post("/chat")
async def chat(
    body: ChatRequest,
    model: ChatModel = Depends(get_chat_model),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    history = trim_history(
        [Message(m.role, m.content) for m in body.messages], settings.chat_max_input_chars
    )
    messages = [Message("system", SYSTEM_PROMPT), *history]
    options = GenerationOptions(max_tokens=body.max_tokens or settings.chat_default_max_tokens)

    async def events() -> AsyncIterator[str]:
        # If the client disconnects, Starlette cancels this generator. Leaving the
        # `async for` closes the HTTP stream to Ollama, which stops generation.
        try:
            async for item in model.stream(messages, options):
                if isinstance(item, Token):
                    yield sse({"type": "token", "text": item.text})
                else:
                    yield sse({"type": "done", "stats": item.stats})
        except LLMError as exc:
            yield sse({"type": "error", "message": str(exc)})
        except Exception:
            logger.exception("Unexpected failure while streaming a chat reply")
            yield sse({"type": "error", "message": "Something went wrong while generating the reply."})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            # no-transform stops proxies and compression from buffering the stream.
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )
