"""Letter Rewrite Unit Tests (issue #36). No LLM calls."""

import logging
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes import cover_letter as route
from app.services.cover_letter import letter_rewrite
from app.services.cover_letter.letter_rewrite import rewrite_letter, split_letter
from app.services.cover_letter.style_guide import STYLES, sign_letter

LETTER = sign_letter(STYLES["english"].example, "english", "Jane Smith")
GREETING, BODY, SIGNATURE = split_letter(LETTER)
PARAGRAPHS = LETTER.split("\n\n")
GERMAN = split_letter(STYLES["german"].example)[1].split("\n\n")[0]
SHORT = "TechFlow needs reliable data. I can help you with that, as my work shows."


@pytest.mark.parametrize("language", list(STYLES))
def test_greeting_and_signature_are_separated(language):
    letter = sign_letter(STYLES[language].example, language, "Jane Smith")
    greeting, body, signature = split_letter(letter)
    assert greeting + body + signature == letter
    assert greeting.strip() == STYLES[language].salutation
    assert "Jane Smith" in signature
    assert "Jane Smith" not in body and STYLES[language].salutation not in body


def test_letter_without_greeting_or_signature_stays_complete():
    assert split_letter("Only one sentence.") == ("", "Only one sentence.", "")


async def _rewrite(outputs, action="shorter", local=None, **options):
    """Rewrite with mocked models. Returns the result, the prompts and the service."""

    def agent(outputs):
        results = [
            o if isinstance(o, Exception) else MagicMock(output=o) for o in outputs
        ]
        return MagicMock(run=AsyncMock(side_effect=results))

    remote, local = agent(outputs), agent(local or [RuntimeError("off")])
    service = MagicMock()
    service.get_provider_config.return_value = {
        "name": "groq",
        "model_1": "m",
        "api_key": "k",
    }
    with (
        patch.object(letter_rewrite, "llm_provider_service", service),
        patch.object(
            letter_rewrite,
            "create_writing_agent",
            side_effect=lambda *_, is_remote, **__: remote if is_remote else local,
        ),
    ):
        result = await rewrite_letter(LETTER, action, company="TechFlow", **options)
    return result, remote.run.call_args.args[0], service


@pytest.mark.asyncio
async def test_only_the_body_is_rewritten_and_sent():
    output = f"Here is the shorter letter:\n\nDear Hiring Manager,\n\n{SHORT}\n\nSincerely,\nJane"
    result, prompt, _ = await _rewrite([output])
    assert result.text == f"{GREETING}{SHORT}{SIGNATURE}"
    assert result.unverified_facts == []
    assert "Jane Smith" not in prompt


@pytest.mark.asyncio
async def test_other_paragraphs_stay_exactly_the_same():
    output = "I would be glad to talk about\nTechFlow's plans."
    result, prompt, _ = await _rewrite([output], "paragraph", paragraph_index=2)
    changed = result.text.split("\n\n")
    assert changed[2] == "I would be glad to talk about TechFlow's plans."
    assert changed[:2] + changed[3:] == PARAGRAPHS[:2] + PARAGRAPHS[3:]
    assert PARAGRAPHS[2] in prompt.split("TEXT TO REWRITE:")[1]


@pytest.mark.asyncio
async def test_paragraph_in_another_language_is_refused():
    result, _, _ = await _rewrite(
        [GERMAN], "paragraph", local=[SHORT], paragraph_index=2
    )
    assert result.source == "local"


@pytest.mark.asyncio
async def test_added_facts_are_reported():
    result, _, _ = await _rewrite([f"{SHORT} At Google I saved 77% with Kubernetes."])
    assert set(result.unverified_facts) == {"77", "Google", "Kubernetes"}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "bad",
    [
        "",
        BODY + " And one more sentence.",
        GERMAN,
        "I can help you with reliable data, as my work shows.",
        RuntimeError("secret letter text"),
    ],
    ids=["empty", "longer", "wrong language", "company missing", "error"],
)
async def test_unusable_result_falls_back_to_the_local_model(bad, caplog):
    with caplog.at_level(logging.WARNING):
        result, _, _ = await _rewrite([bad], local=[SHORT])
    assert result.source == "local"
    assert SHORT in result.text
    assert "secret" not in caplog.text


@pytest.mark.asyncio
async def test_rate_limit_is_reported_for_failover():
    error = RuntimeError("429 rate limit exceeded")
    _, _, service = await _rewrite([error], local=[SHORT])
    service.report_rate_limit.assert_called_once_with("groq")


@pytest.mark.parametrize(
    "error, status", [(IndexError("no"), 422), (RuntimeError("secret"), 502)]
)
def test_route_errors_do_not_reveal_details(error, status):
    app = FastAPI()
    app.include_router(route.router, prefix="/api")
    body = {"text": LETTER, "action": "shorter"}
    with patch.object(route, "rewrite_letter", AsyncMock(side_effect=error)):
        response = TestClient(app).post("/api/cover-letter/rewrite", json=body)
    assert response.status_code == status
    assert "secret" not in response.text


@pytest.mark.asyncio
@pytest.mark.parametrize("index", [None, -1, 0, len(PARAGRAPHS) - 1, 99])
async def test_greeting_signature_and_missing_paragraphs_are_refused(index):
    with pytest.raises(IndexError):
        await rewrite_letter(LETTER, "paragraph", index)
