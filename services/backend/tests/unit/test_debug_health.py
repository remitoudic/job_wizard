"""The health report must not be slower than its slowest check (issue #51)."""

import asyncio
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from app.api.routes import debug

DELAY = 0.2


def slow(result=None, delay=DELAY):
    async def call(*_args, **_kwargs):
        await asyncio.sleep(delay)
        return result

    return AsyncMock(side_effect=call)


@pytest.fixture(autouse=True)
def no_saved_checks():
    debug._openrouter_passed.clear()
    yield
    debug._openrouter_passed.clear()


@pytest.fixture
def services():
    """All services are configured, and each one answers after DELAY."""
    model = MagicMock(model="model")
    ollama_client = MagicMock(
        list=slow(MagicMock(models=[model])), generate=slow(MagicMock())
    )
    temporal = MagicMock()
    temporal.service_client.check_health = slow()
    response = MagicMock(status_code=200)
    with (
        patch.object(debug, "settings") as settings,
        patch.object(debug.ollama, "AsyncClient", return_value=ollama_client),
        patch.object(debug, "get_temporal_client", AsyncMock(return_value=temporal)),
        patch("httpx.AsyncClient.post", slow(response)) as post,
        patch("httpx.AsyncClient.get", slow(response)),
        patch.object(debug.cloudinary.api, "ping", lambda: time.sleep(DELAY)),
    ):
        settings.OLLAMA_MODEL = "model"
        yield MagicMock(
            settings=settings, ollama=ollama_client, temporal=temporal, post=post
        )


async def report():
    return await debug.debug_health(session=MagicMock(), current_user=MagicMock())


async def test_checks_run_at_the_same_time(services):
    start = time.perf_counter()
    result = await report()
    duration = time.perf_counter() - start

    # Seven waits of DELAY. The longest single check is Ollama with two of them.
    assert duration < 4 * DELAY
    for name in ("database", "ollama", "cloudinary", "llamacloud", "temporal"):
        assert result[name]["status"] == "ok", name
    assert result["ollama"]["inference_status"] == "ok"
    assert result["providers"]["groq"]["inference_status"] == "ok"
    assert result["providers"]["openrouter"]["inference_status"] == "ok"


async def test_slow_services_are_reported_and_do_not_hide_others(services):
    services.temporal.service_client.check_health = slow(delay=30)
    services.post.side_effect = slow(delay=30).side_effect
    services.ollama.generate = slow(delay=30)
    with (
        patch.object(debug, "CHECK_TIMEOUT", 0.5),
        patch.object(debug, "OLLAMA_INFERENCE_TIMEOUT", 0.5),
    ):
        result = await report()

    message = "No answer within 0.5 seconds"
    assert result["temporal"]["status"] == "error"
    assert result["temporal"]["message"] == message
    assert result["temporal"]["host"] == services.settings.TEMPORAL_HOST
    assert result["providers"]["groq"]["status"] == "error"
    assert result["providers"]["groq"]["inference_error"] == message
    assert result["ollama"]["status"] == "ok"
    assert result["ollama"]["inference_status"] == "error"
    assert result["ollama"]["inference_error"] == message
    assert result["cloudinary"]["status"] == "ok"
    assert result["database"]["status"] == "ok"


async def test_errors_and_missing_keys_are_reported(services):
    services.ollama.list = AsyncMock(side_effect=ConnectionError("refused"))
    services.settings.GROQ_API_KEY = ""
    services.settings.CLOUDINARY_URL = ""
    services.settings.LLAMA_CLOUD_API_KEY = ""
    result = await report()

    assert result["ollama"]["status"] == "error"
    assert result["ollama"]["message"] == "refused"
    assert result["ollama"]["inference_status"] == "error"
    assert result["providers"]["groq"]["inference_status"] == "skipped"
    assert result["cloudinary"]["status"] == "skipped"
    assert result["llamacloud"]["status"] == "skipped"


def openrouter_calls(post):
    return [c for c in post.call_args_list if "openrouter" in c.args[0]]


async def test_passed_openrouter_check_is_reused_to_save_free_requests(services):
    await report()
    result = await report()
    assert result["providers"]["openrouter"]["inference_status"] == "ok"
    assert len(openrouter_calls(services.post)) == 1

    with patch.object(debug, "OPENROUTER_CHECK_TTL", 0):
        await report()
    assert len(openrouter_calls(services.post)) == 2


async def test_failed_openrouter_check_is_repeated(services):
    failed = MagicMock(status_code=404)
    failed.json.return_value = {"error": {"message": "Provider returned error"}}
    services.post.side_effect = slow(failed, delay=0).side_effect
    result = await report()
    assert result["providers"]["openrouter"]["status"] == "error"

    services.post.side_effect = slow(MagicMock(status_code=200), delay=0).side_effect
    result = await report()
    assert result["providers"]["openrouter"]["status"] == "ok"


async def test_slow_ollama_request_is_not_cancelled(services):
    """Cancelling it would stop the loading of the model, and every check would fail."""
    finished = asyncio.Event()

    async def load_and_answer(**_kwargs):
        await asyncio.sleep(DELAY)
        finished.set()

    services.ollama.generate = load_and_answer
    with patch.object(debug, "OLLAMA_INFERENCE_TIMEOUT", DELAY / 4):
        result = await debug.check_ollama()
    assert result["inference_status"] == "error"

    await asyncio.wait_for(finished.wait(), 5 * DELAY)
