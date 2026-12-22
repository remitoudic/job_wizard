"""
Rewrite a finished letter, or one paragraph of it, on the user's request.

The model only sees the letter, not the CV. So it has no reason to add facts, and every
fact it does add can be reported. Greeting and signature are never sent to the model.
"""

import asyncio
import logging
import re
from typing import Any, Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel

from app.core.config import settings
from app.services.cover_letter.fact_check import find_unsupported_facts
from app.services.cover_letter.llm_service import find_signature_start
from app.services.cover_letter.quality_checks import check_letter, detect_language
from app.services.cover_letter.style_guide import get_style
from app.services.cover_letter.templates.base import BaseTemplate
from app.services.platform.agents import create_writing_agent
from app.services.platform.llm_provider_service import (
    classify_provider_error,
    llm_provider_service,
)

logger = logging.getLogger(__name__)

RewriteAction = Literal["shorter", "more_formal", "paragraph"]

REMOTE_TIMEOUT_SECONDS = 20.0
# Stays below the usual 60 seconds after which a proxy closes the request.
TOTAL_TIMEOUT_SECONDS = 55.0

_INSTRUCTIONS = {
    "shorter": (
        "Make the letter about a third shorter. Keep the strongest evidence and "
        "remove repetition. Keep the paragraph breaks."
    ),
    "more_formal": (
        "Make the letter more formal: precise, courteous and without colloquial "
        "words. Keep the length and the paragraph breaks."
    ),
    "paragraph": (
        "Rewrite only this paragraph with different wording and a clearer flow. "
        "Keep its meaning and roughly its length. Return one paragraph."
    ),
}
_GREETING = re.compile(
    r"^(?:Dear|Hi|Hello|Sehr|Hallo|Guten|Madame|Monsieur|Bonjour|Estimad[oa]|"
    r"Buen[oa]s|Hola|A quien corresponda)\b.{0,100}$",
    re.I,
)


class RewriteResult(BaseModel):
    text: str
    source: str
    unverified_facts: List[str] = []


def split_letter(text: str) -> Tuple[str, str, str]:
    """Split a letter into greeting, body and signature. Joined, they are the input."""
    lines = text.split("\n")
    first = next((i for i, line in enumerate(lines) if line.strip()), 0)
    start = first + 1 if _GREETING.match(lines[first].strip()) else 0
    end = find_signature_start(lines)
    end = len(lines) if end is None else max(end, start)
    greeting = "".join(f"{line}\n" for line in lines[:start])
    body = "\n".join(lines[start:end])
    signature = "\n" + "\n".join(lines[end:]) if end < len(lines) else ""
    # Blank lines around the body belong to the greeting and the signature
    core = body.strip()
    offset = body.find(core) if core else 0
    return greeting + body[:offset], core, body[offset + len(core) :] + signature


def _clean_output(output: str) -> str:
    """Remove what models like to add around the text: fences, comments, greetings."""
    text = BaseTemplate.sanitize_text(output).strip()
    text = re.sub(r"^```\w*\n|\n```$", "", text).strip()
    first, separator, rest = text.partition("\n\n")
    if separator and first.endswith(":") and len(first) < 150:
        text = rest  # "Here is the shorter version:"
    return split_letter(text)[1]


def _build_prompt(action: RewriteAction, text: str, letter: str, language: str) -> str:
    style = get_style(language)
    banned = ", ".join(f'"{phrase}"' for phrase in style.banned_phrases)
    context = f"THE WHOLE LETTER, for context:\n{letter}\n\n" if text != letter else ""
    return (
        f"{context}TEXT TO REWRITE:\n{text}\n\n"
        f"TASK: {_INSTRUCTIONS[action]}\n\n"
        f"RULES:\n1. Write in {style.name}. {style.tone}\n"
        "2. Use only facts from the text above. Never add, change or invent names, "
        "numbers, skills or employers.\n"
        "3. Return only the rewritten text as plain text: no greeting, sign-off, "
        "signature, comments or Markdown.\n"
        f"4. Do not use these phrases: {banned}."
    )


async def _write(agent: Any, prompt: str, timeout: float) -> str:
    result = await asyncio.wait_for(agent.run(prompt), timeout=timeout)
    if getattr(getattr(result, "response", None), "finish_reason", None) == "length":
        raise ValueError("The rewritten text was cut off")
    return _clean_output(result.output or "")


def _serious_issues(body: str, language: str, company: str) -> set:
    return {i.code for i in check_letter(body, language, company) if not i.is_minor}


async def _rewrite(
    letter: str,
    action: RewriteAction,
    paragraph_index: Optional[int],
    language: str,
    company: str,
) -> RewriteResult:
    greeting, body, signature = split_letter(letter)
    paragraphs = letter.split("\n\n")
    if action == "paragraph":
        if paragraph_index is None or not 0 <= paragraph_index < len(paragraphs):
            raise IndexError("This paragraph does not exist")
        original = paragraphs[paragraph_index].strip()
        if not original or original not in body:
            raise IndexError("This paragraph cannot be rewritten")
    else:
        original = body
        if not original:
            raise IndexError("The letter is empty")

    def finish(text: str, source: str) -> RewriteResult:
        """Put the text back into the letter. Raises when it is not usable."""
        if not text:
            raise ValueError("The model returned no text")
        if action == "shorter" and len(text.split()) >= len(original.split()):
            raise ValueError("The text did not become shorter")
        # Within the whole letter, one paragraph in another language can go unnoticed
        if detect_language(text) not in (None, language):
            raise ValueError("The text is in another language")
        if action == "paragraph":
            text = re.sub(r"\s*\n\s*", " ", text)
            changed = [*paragraphs]
            changed[paragraph_index] = text
            result = "\n\n".join(changed)
        else:
            result = f"{greeting}{text}{signature}"
        new_issues = _serious_issues(split_letter(result)[1], language, company)
        new_issues -= _serious_issues(body, language, company)
        if new_issues:
            raise ValueError(f"New problems: {sorted(new_issues)}")
        return RewriteResult(
            text=result,
            source=source,
            unverified_facts=find_unsupported_facts(text, [letter, company]),
        )

    prompt = _build_prompt(action, original, body, language)
    tried = set()
    while True:
        config: Dict[str, Any] = llm_provider_service.get_provider_config()
        name = config.get("name", "")
        has_auth = config.get("api_key") or config.get("strip_auth_header")
        if not has_auth or name in tried:
            break
        tried.add(name)
        try:
            agent = create_writing_agent(
                config["model_1"], is_remote=True, provider_config=config
            )
            text = await _write(agent, prompt, REMOTE_TIMEOUT_SECONDS)
            return finish(text, name)
        except Exception as e:
            # The message could quote the letter, so only the type is logged.
            logger.warning(f"Rewrite with {name} failed: {type(e).__name__}")
            if classify_provider_error(e) in (
                "rate_limit",
                "server_error",
                "auth_error",
            ):
                llm_provider_service.report_rate_limit(name)

    agent = create_writing_agent(settings.OLLAMA_MODEL, is_remote=False)
    return finish(await _write(agent, prompt, TOTAL_TIMEOUT_SECONDS), "local")


async def rewrite_letter(
    letter: str,
    action: RewriteAction,
    paragraph_index: Optional[int] = None,
    language: str = "english",
    company: str = "",
) -> RewriteResult:
    """
    Return the whole letter with the requested change.

    Raises IndexError when there is nothing to rewrite, and other exceptions when no
    model returned a usable text.
    """
    return await asyncio.wait_for(
        _rewrite(letter, action, paragraph_index, language, company),
        timeout=TOTAL_TIMEOUT_SECONDS,
    )
