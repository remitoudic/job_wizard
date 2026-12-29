from fastapi import APIRouter, Depends
from typing import Any, Awaitable, Callable, Dict
import asyncio
import httpx
import ollama
import cloudinary
import cloudinary.api
import time
from sqlalchemy import text
from sqlmodel import Session
import logfire

from app.api.deps import SessionDep, get_current_superuser
from database_pkg.models.user import User
from app.core.config import settings
from app.core.pubsub import pubsub_manager
from app.core.temporal import get_temporal_client

router = APIRouter(prefix="/debug", tags=["debug"])

# Time limits in seconds, so one slow service cannot hold up the whole report
CHECK_TIMEOUT = 5.0
# Ollama may have to load the model into memory first
OLLAMA_INFERENCE_TIMEOUT = 25.0
# Keeps running requests from being garbage collected
_ollama_requests: set[asyncio.Future] = set()
# OpenRouter allows 50 free requests per day, so a passed check is reused
OPENROUTER_CHECK_TTL = 3600.0
_openrouter_passed: Dict[tuple[str, str], tuple[float, Dict[str, Any]]] = {}


def describe_error(error: Exception, timeout: float) -> str:
    if isinstance(error, asyncio.TimeoutError):
        return f"No answer within {timeout:g} seconds"
    return str(error) or type(error).__name__


def elapsed_ms(start_time: float) -> float:
    return round((time.perf_counter() - start_time) * 1000, 2)


async def run_check(
    check: Callable[[], Awaitable[Dict[str, Any]]],
) -> Dict[str, Any]:
    """Run one check with a time limit. A failure is reported, never raised."""
    try:
        return await asyncio.wait_for(check(), CHECK_TIMEOUT)
    except Exception as e:
        return {"status": "error", "message": describe_error(e, CHECK_TIMEOUT)}


async def check_database(session: Session) -> Dict[str, Any]:
    start_time = time.perf_counter()
    session.exec(text("SELECT 1")).first()
    latency_ms = elapsed_ms(start_time)
    is_pubsub_active = (
        pubsub_manager._running
        and pubsub_manager._task
        and not pubsub_manager._task.done()
    )
    return {
        "status": "ok",
        "latency_ms": latency_ms,
        "pubsub": "active" if is_pubsub_active else "down",
    }


def _ollama_request_done(request: asyncio.Future) -> None:
    _ollama_requests.discard(request)
    if not request.cancelled():
        request.exception()  # Mark a late error as seen


async def check_ollama() -> Dict[str, Any]:
    client = ollama.AsyncClient(host=settings.OLLAMA_HOST)
    try:
        start_time = time.perf_counter()
        models_resp = await asyncio.wait_for(client.list(), CHECK_TIMEOUT)
        latency_ms = elapsed_ms(start_time)
    except Exception as e:
        message = describe_error(e, CHECK_TIMEOUT)
        return {
            "status": "error",
            "message": message,
            "host": settings.OLLAMA_HOST,
            "inference_status": "error",
            "inference_error": f"Failed to connect: {message}",
        }

    # Check if the configured model is pre-pulled
    # models_resp is a Pydantic model with a .models attribute (not a dict)
    available_models = [m.model for m in getattr(models_resp, "models", [])]
    model_ready = (
        settings.OLLAMA_MODEL in available_models
        or f"{settings.OLLAMA_MODEL}:latest" in available_models
    )

    # Test active model inference
    inference_status = "error"
    inference_error = ""
    if model_ready:
        try:
            # Ollama stops loading the model when the request is cancelled, so the
            # request goes on after the time limit and a later check can pass.
            request = asyncio.ensure_future(
                client.generate(
                    model=settings.OLLAMA_MODEL,
                    prompt="ping",
                    options={"num_predict": 1},
                )
            )
            _ollama_requests.add(request)
            request.add_done_callback(_ollama_request_done)
            await asyncio.wait_for(asyncio.shield(request), OLLAMA_INFERENCE_TIMEOUT)
            inference_status = "ok"
        except Exception as e:
            inference_error = describe_error(e, OLLAMA_INFERENCE_TIMEOUT)
    else:
        inference_error = f"Model '{settings.OLLAMA_MODEL}' not loaded in Ollama"

    return {
        "status": "ok",
        "latency_ms": latency_ms,
        "host": settings.OLLAMA_HOST,
        "configured_model": settings.OLLAMA_MODEL,
        "model_ready": model_ready,
        "available_models_count": len(available_models),
        "inference_status": inference_status,
        "inference_error": inference_error,
    }


async def check_provider(url: str, api_key: str | None, model: str) -> Dict[str, Any]:
    """Send a minimal request to an OpenAI-compatible provider."""
    if not api_key:
        message = "No API key configured"
        return {
            "status": "skipped",
            "message": message,
            "inference_status": "skipped",
            "inference_error": message,
        }

    async def ping() -> Dict[str, Any]:
        async with httpx.AsyncClient(timeout=CHECK_TIMEOUT) as http_client:
            start_time = time.perf_counter()
            resp = await http_client.post(
                url,
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": "ping"}],
                    "max_tokens": 1,
                },
            )
            latency_ms = elapsed_ms(start_time)

        inference_error = ""
        if resp.status_code != 200:
            try:
                inference_error = (
                    resp.json()
                    .get("error", {})
                    .get("message", f"HTTP {resp.status_code}")
                )
            except Exception:
                inference_error = f"HTTP {resp.status_code}: {resp.text}"
        status = "ok" if resp.status_code == 200 else "error"
        return {
            "status": status,
            "status_code": resp.status_code,
            "latency_ms": latency_ms,
            "inference_status": status,
            "inference_error": inference_error,
        }

    result = await run_check(ping)
    if "message" in result:
        result.update(inference_status="error", inference_error=result["message"])
    return result


async def check_openrouter() -> Dict[str, Any]:
    """Check OpenRouter, but reuse a passed check to save the daily free requests."""
    key = (settings.OPENROUTER_API_KEY, settings.OPENROUTER_MODEL)
    passed = _openrouter_passed.get(key)
    if passed and time.monotonic() - passed[0] < OPENROUTER_CHECK_TTL:
        return passed[1]

    result = await check_provider("https://openrouter.ai/api/v1/chat/completions", *key)
    if result["status"] == "ok":
        _openrouter_passed[key] = (time.monotonic(), result)
    return result


async def check_cloudinary() -> Dict[str, Any]:
    if not settings.CLOUDINARY_URL:
        return {"status": "skipped", "message": "No Cloudinary URL configured"}
    start_time = time.perf_counter()
    # cloudinary.api.ping() is sync/blocking — run in threadpool to avoid blocking the event loop
    await asyncio.to_thread(cloudinary.api.ping)
    return {"status": "ok", "latency_ms": elapsed_ms(start_time)}


async def check_llamacloud() -> Dict[str, Any]:
    """Simple reachability check to LlamaIndex Cloud API (CV parsing)."""
    if not settings.LLAMA_CLOUD_API_KEY:
        return {"status": "skipped", "message": "No LlamaCloud API key configured"}
    async with httpx.AsyncClient(timeout=CHECK_TIMEOUT) as http_client:
        start_time = time.perf_counter()
        resp = await http_client.get("https://api.cloud.llamaindex.ai/api/health")
        return {
            "status": "ok" if resp.status_code == 200 else "error",
            "status_code": resp.status_code,
            "latency_ms": elapsed_ms(start_time),
        }


async def check_temporal() -> Dict[str, Any]:
    start_time = time.perf_counter()
    temporal_client = await get_temporal_client()
    await temporal_client.service_client.check_health()
    return {
        "status": "ok",
        "latency_ms": elapsed_ms(start_time),
        "namespace": settings.TEMPORAL_NAMESPACE,
    }


@router.get("/health")
async def debug_health(
    session: SessionDep,
    current_user: User = Depends(get_current_superuser),
) -> Dict[str, Any]:
    """
    Diagnostic endpoint to check connectivity with all external services.
    The checks run at the same time, so it takes as long as the slowest one.
    Only accessible to superusers.
    """
    (
        database,
        ollama_result,
        groq,
        openrouter,
        cloudinary_result,
        llamacloud,
        temporal,
    ) = await asyncio.gather(
        run_check(lambda: check_database(session)),
        check_ollama(),
        check_provider(
            "https://api.groq.com/openai/v1/chat/completions",
            settings.GROQ_API_KEY,
            settings.GROQ_MODEL_1,
        ),
        check_openrouter(),
        run_check(check_cloudinary),
        run_check(check_llamacloud),
        run_check(check_temporal),
    )

    results = {
        "database": database,
        "ollama": ollama_result,
        "providers": {"groq": groq, "openrouter": openrouter},
        "cloudinary": cloudinary_result,
        "llamacloud": llamacloud,
        "temporal": {**temporal, "host": settings.TEMPORAL_HOST},
    }

    logfire.info("Debug health check performed", results=results)
    return results
