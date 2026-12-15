import asyncio
import json

import httpx
import pytest

from app.llm import Done, GenerationOptions, LLMError, Message, Token
from app.llm.ollama import OllamaChatModel

OPTIONS = GenerationOptions(max_tokens=100)
MESSAGES = [Message("system", "Be brief."), Message("user", "Hi")]


def ndjson(*chunks):
    return ("\n".join(json.dumps(c) for c in chunks) + "\n").encode()


def token_chunk(text):
    return {"message": {"role": "assistant", "content": text}, "done": False}


DONE_CHUNK = {
    "message": {"role": "assistant", "content": ""},
    "done": True,
    "total_duration": 3_000_000_000,
    "load_duration": 400_000_000,
    "prompt_eval_count": 25,
    "eval_count": 10,
    "eval_duration": 2_000_000_000,
}


def make_model(handler):
    return OllamaChatModel(
        base_url="http://ollama.test",
        model="llama3.2:1b",
        num_ctx=2048,
        timeout_seconds=5,
        transport=httpx.MockTransport(handler),
    )


def collect(model):
    async def run():
        return [item async for item in model.stream(MESSAGES, OPTIONS)]

    return asyncio.run(run())


def test_streams_tokens_and_reports_stats():
    model = make_model(
        lambda request: httpx.Response(
            200, content=ndjson(token_chunk("Hel"), token_chunk("lo"), DONE_CHUNK)
        )
    )

    items = collect(model)

    assert items[:2] == [Token("Hel"), Token("lo")]
    done = items[2]
    assert isinstance(done, Done)
    assert done.stats["prompt_tokens"] == 25
    assert done.stats["completion_tokens"] == 10
    assert done.stats["tokens_per_second"] == 5.0  # 10 tokens over 2 seconds
    assert done.stats["load_ms"] == 400
    assert done.stats["ttft_ms"] is not None


def test_sends_model_context_and_limits_to_ollama():
    seen = {}

    def handler(request):
        seen["path"] = request.url.path
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, content=ndjson(DONE_CHUNK))

    collect(make_model(handler))

    assert seen["path"] == "/api/chat"
    assert seen["body"]["model"] == "llama3.2:1b"
    assert seen["body"]["stream"] is True
    assert seen["body"]["options"]["num_ctx"] == 2048
    assert seen["body"]["options"]["num_predict"] == 100
    assert seen["body"]["messages"][0] == {"role": "system", "content": "Be brief."}


def test_missing_model_gives_an_actionable_message():
    model = make_model(
        lambda request: httpx.Response(404, json={"error": "model 'llama3.2:1b' not found"})
    )

    with pytest.raises(LLMError, match="make pull-model"):
        collect(model)


def test_unreachable_server_gives_a_friendly_message():
    def handler(request):
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(LLMError, match="Cannot reach the model server"):
        collect(make_model(handler))


def test_timeout_gives_a_friendly_message():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(LLMError, match="too long"):
        collect(make_model(handler))


def test_stream_that_ends_without_done_is_an_error():
    model = make_model(lambda request: httpx.Response(200, content=ndjson(token_chunk("Hel"))))

    with pytest.raises(LLMError, match="stopped before finishing"):
        collect(model)


def test_error_line_inside_the_stream_is_reported_without_details():
    model = make_model(
        lambda request: httpx.Response(200, content=ndjson({"error": "internal detail: /root/.ollama"}))
    )

    with pytest.raises(LLMError) as excinfo:
        collect(model)
    assert "/root" not in str(excinfo.value)
