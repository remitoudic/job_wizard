"""Compare a job with the CV, to show the user how well they fit."""

import asyncio
import logging
import re
from typing import List

from pydantic import BaseModel

from app.services.cover_letter.job_brief import RequirementMatch, create_job_brief
from app.services.platform.llm_provider_service import llm_provider_service

logger = logging.getLogger(__name__)

REMOTE_TIMEOUT_SECONDS = 20.0
TOTAL_TIMEOUT_SECONDS = 55.0
# Share of the words of a quote that must be in the CV
MIN_QUOTED = 0.8


class JobMatchResult(BaseModel):
    matches: List[RequirementMatch]


def is_quoted(evidence: str, cv_text: str) -> bool:
    """True when nearly all words of the evidence are in the CV."""
    words = re.findall(r"\w{3,}", evidence.lower())
    known = set(re.findall(r"\w{3,}", cv_text.lower()))
    return bool(words) and sum(w in known for w in words) / len(words) >= MIN_QUOTED


async def _match(job_description: str, cv_text: str) -> JobMatchResult:
    config = llm_provider_service.get_provider_config()
    brief = None
    if config.get("api_key") or config.get("strip_auth_header"):
        try:
            brief = await asyncio.wait_for(
                create_job_brief(job_description, cv_text, config),
                timeout=REMOTE_TIMEOUT_SECONDS,
            )
        except Exception as e:
            # The message could quote the CV, so only the type is logged.
            logger.warning(f"Job match with provider failed: {type(e).__name__}")
    if brief is None:
        brief = await create_job_brief(
            job_description, cv_text, llm_provider_service.get_ollama_config()
        )
    if not brief.matches:
        raise ValueError("No requirements found")

    # Users see this as proof, so the evidence must really be in their CV
    return JobMatchResult(
        matches=[
            match
            if match.evidence and is_quoted(match.evidence, cv_text)
            else match.model_copy(update={"evidence": None})
            for match in brief.matches
        ]
    )


async def match_job(job_description: str, cv_text: str) -> JobMatchResult:
    """Raises an exception when no model returns a usable list."""
    return await asyncio.wait_for(
        _match(job_description, cv_text), timeout=TOTAL_TIMEOUT_SECONDS
    )
