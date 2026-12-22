"""
Prepare the job description and CV for LLM prompts.

Limits come from settings: remote models get more text than the local model, whose
context window (4,096 tokens by default in Ollama) also has to hold the answer.
"""

import html
import re
from typing import Optional

from bs4 import BeautifulSoup

TRUNCATION_MARK = "[...]"

_HTML_TAG = re.compile(
    r"</?(?:p|br|li|ul|ol|div|h[1-6]|strong|b|em|span)\b[^>]*>", re.I
)
_HTML_BLOCK = re.compile(r"<(?:br|/p|/li|/div|/h[1-6]|ul|ol|/ul|/ol)\b[^>]*>", re.I)

# "Skills: Python, Go", "## Technical Skills", "Kenntnisse", ...
_SKILLS_HEADING = re.compile(
    r"^[\s#*_]*(?:(?:technical|key|core|it|hard)[ -])?"
    r"(?:skills|kenntnisse|fähigkeiten|kompetenzen|compétences|habilidades|competencias)"
    r"[\s*_]*(?::.*)?$",
    re.I,
)
_MAX_SKILLS_LINES = 15


def clean_job_text(text: Optional[str]) -> str:
    """Return the job description as plain text. Some job sites deliver HTML."""
    text = text or ""
    if "&lt;" in text and "<" not in text:
        text = html.unescape(text)
    if _HTML_TAG.search(text):
        text = _HTML_BLOCK.sub(lambda m: f"\n{m.group(0)}", text)
        text = BeautifulSoup(text, "html.parser").get_text()
    return re.sub(r"\s*\n\s*", "\n", text).strip()


def truncate_text(text: Optional[str], limit: int) -> str:
    """Shorten text to at most `limit` characters without cutting a word."""
    text = (text or "").strip()
    if len(text) <= limit:
        return text

    room = limit - len(TRUNCATION_MARK) - 1
    if room <= 0:
        return text[: max(limit, 0)]
    head = text[: room + 1]
    cut = max(head.rfind(" "), head.rfind("\n"))
    if cut <= 0:
        cut = room
    return f"{head[:cut].rstrip()} {TRUNCATION_MARK}"


def fit_cv_text(text: Optional[str], limit: int) -> str:
    """
    Shorten a CV to `limit` characters, keeping its beginning and its skills.

    CVs list the most recent experience first, so the beginning matters most. The
    skills section often comes last and would otherwise be the first part lost.
    """
    text = (text or "").strip()
    if len(text) <= limit:
        return text

    lines = text.split("\n")
    start = next(
        (i for i, line in enumerate(lines) if _SKILLS_HEADING.match(line)), None
    )
    if start is None:
        return truncate_text(text, limit)

    end = start + 1
    while end < len(lines) and end - start < _MAX_SKILLS_LINES:
        # A new Markdown heading or a blank line after some content ends the section.
        is_heading = lines[end].lstrip().startswith("#")
        ends_block = not lines[end].strip() and any(
            line.strip() for line in lines[start + 1 : end] or [lines[start]]
        )
        if is_heading or (ends_block and end > start + 1):
            break
        end += 1

    skills = truncate_text("\n".join(lines[start:end]), limit // 4)
    rest = "\n".join(lines[:start] + lines[end:])
    return f"{truncate_text(rest, limit - len(skills) - 2)}\n\n{skills}"
