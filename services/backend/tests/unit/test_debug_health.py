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
