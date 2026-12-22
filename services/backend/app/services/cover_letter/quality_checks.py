"""
Rule-based quality checks for finished letters. They are fast and need no LLM.

`check_letter` expects the body without sign-off and name, as returned by
`LLMService.clean_model_output`.
"""

import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

from app.services.cover_letter.style_guide import LETTER_WORDS, get_style

# Models miss the requested length slightly. Only clear misses count as a problem.
LENGTH_TOLERANCE = 0.25

# Frequent short words that hardly overlap between the four languages.
_COMMON_WORDS = {
    "english": "the and of to with my for that your have is this at from would",
    "german": "und der die das ich mit bei für ein eine zu ist den von sie ihre",
    "french": "le les et des une vous je dans pour avec sur votre mon est du au",
    "spanish": "el los y las una con en para por mi su del que al como se",
}
_COMMON_WORDS = {name: set(words.split()) for name, words in _COMMON_WORDS.items()}
_MIN_WORDS_FOR_LANGUAGE = 20

_PLACEHOLDER = re.compile(r"\[[^\]\n]{2,60}\]|\{\{?[^}\n]{2,60}\}|<[A-Za-z][A-Za-z ]+>")
_COMPLETE_ENDING = re.compile(r"[.!?][\"')]*$")
_LEGAL_FORM = re.compile(
    r"[\s,]+(?:gmbh(?:\s*&\s*co\.?\s*kg)?|ag|se|kg|ltd|limited|inc|llc|plc|corp"
    r"|s\.?a\.?s?|s\.?l\.?|sarl)\.?$",
    re.I,
)


# A letter with only these problems is still usable when nothing better is ready.
MINOR_ISSUES = {"banned_phrase", "too_short", "too_long"}


@dataclass(frozen=True)
class QualityIssue:
    """One failed check. `detail` never contains text from the letter."""

    code: str
    detail: str

    @property
    def is_minor(self) -> bool:
        return self.code in MINOR_ISSUES


def detect_language(text: str) -> Optional[str]:
    """Guess the language from frequent words, or None when the text is too short."""
    words = re.findall(r"[^\W\d_]+", text.lower())
    if len(words) < _MIN_WORDS_FOR_LANGUAGE:
        return None
    hits = {
        name: sum(word in common for word in words)
        for name, common in _COMMON_WORDS.items()
    }
    best = max(hits, key=lambda name: hits[name])
    return best if hits[best] else None


def _mentions_company(text: str, company: str) -> bool:
    name = _LEGAL_FORM.sub("", company.strip())
    normalized = [re.sub(r"[\W_]+", "", value.lower()) for value in (text, name)]
    return normalized[1] in normalized[0]


def check_letter(
    body: str,
    language: str,
    company: str,
    words: Tuple[int, int] = LETTER_WORDS,
) -> List[QualityIssue]:
    """Return every problem found in a letter. An empty list means it passed."""
    issues = []
    language = (language or "english").strip().lower()

    detected = detect_language(body)
    if detected and detected != language:
        issues.append(QualityIssue("language", f"{detected} instead of {language}"))

    count = len(body.split())
    if count < words[0] * (1 - LENGTH_TOLERANCE):
        issues.append(QualityIssue("too_short", f"{count} words"))
    elif count > words[1] * (1 + LENGTH_TOLERANCE):
        issues.append(QualityIssue("too_long", f"{count} words"))

    if company and not _mentions_company(body, company):
        issues.append(QualityIssue("company_missing", "company is not mentioned"))

    if _PLACEHOLDER.search(body):
        issues.append(QualityIssue("placeholder", "contains a placeholder"))

    lowered = body.lower()
    banned = [p for p in get_style(language).banned_phrases if p in lowered]
    if banned:
        issues.append(QualityIssue("banned_phrase", ", ".join(banned)))

    if not _COMPLETE_ENDING.search(body.strip()):
        issues.append(QualityIssue("incomplete", "does not end with a full sentence"))

    return issues
