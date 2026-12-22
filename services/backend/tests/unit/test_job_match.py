"""Job Match Unit Tests (issue #37). No LLM calls."""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes import cover_letter as route
from app.services.cover_letter import job_match
from app.services.cover_letter.job_brief import JobBrief, RequirementMatch
from app.services.cover_letter.job_match import is_quoted, match_job
from app.services.cover_letter.stored_cv import read_stored_cv

CV = "Senior Engineer at Northwind (2017 to now). Kafka pipeline, 900k events per day."
STORED = {
    "contact": {"name": "Alex"},
    "summary": "Builds data systems",
    "experiences": [{"title": "Engineer", "company": "Northwind", "description": None}],
    "skills": ["Kafka", "Python"],
}


def _brief(*evidence):
    matches = [RequirementMatch(requirement="Kafka", evidence=e) for e in evidence]
    return JobBrief(challenge="c", tone="t", matches=matches)


@pytest.mark.parametrize(
    "evidence, expected",
    [
        ("Kafka pipeline with 900k events per day", True),
        ("Praised by every manager for brilliant leadership", False),
        ("...", False),
    ],
)
def test_evidence_must_be_quoted_from_the_cv(evidence, expected):
    assert is_quoted(evidence, CV) is expected


async def _match(create, api_key="k"):
    service = MagicMock()
    service.get_provider_config.return_value = {"name": "groq", "api_key": api_key}
    service.get_ollama_config.return_value = {"name": "ollama"}
    with (
        patch.object(job_match, "llm_provider_service", service),
        patch.object(job_match, "create_job_brief", create),
    ):
        return await match_job("Job", CV)


@pytest.mark.asyncio
async def test_unproven_requirements_are_kept_without_evidence():
    brief = _brief("Kafka pipeline", "Praised for brilliant leadership", None)
    result = await _match(AsyncMock(return_value=brief))
    assert [m.evidence for m in result.matches] == ["Kafka pipeline", None, None]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "api_key, calls", [("k", ["groq", "ollama"]), ("", ["ollama"])]
)
async def test_local_model_is_the_fallback(api_key, calls, caplog):
    async def create(_job, _cv, config):
        used.append(config["name"])
        if config["name"] == "groq":
            raise RuntimeError("secret cv text")
        return _brief("Kafka pipeline")

    used = []
    result = await _match(create, api_key)
    assert used == calls
    assert result.matches[0].evidence == "Kafka pipeline"
    assert "secret" not in caplog.text


@pytest.mark.asyncio
async def test_empty_list_is_an_error():
    with pytest.raises(ValueError):
        await _match(AsyncMock(return_value=_brief()))


def _post(match, context_text):
    app = FastAPI()
    app.include_router(route.router, prefix="/api")
    with patch.object(route, "match_job", match):
        return TestClient(app).post(
            "/api/job-match",
            json={"job_description": "Job", "context_text": context_text},
        )


def test_route_reads_stored_and_uploaded_cvs():
    match = AsyncMock(return_value={"matches": [{"requirement": "Kafka"}]})
    assert _post(match, json.dumps(STORED)).json()["matches"][0]["evidence"] is None
    text = match.call_args.args[1]
    assert "Engineer at Northwind" in text and "Skills: Kafka, Python" in text
    assert "Alex" not in text  # contact details are not needed
    _post(match, "Plain CV")
    assert match.call_args.args[1] == "Plain CV"


def test_route_errors_do_not_reveal_details():
    response = _post(AsyncMock(side_effect=RuntimeError("secret")), "CV")
    assert response.status_code == 502
    assert "secret" not in response.text


@pytest.mark.parametrize("text", [None, "", "Plain CV", "[1]", '{"a": 1}'])
def test_other_texts_are_not_stored_cvs(text):
    assert read_stored_cv(text) is None
