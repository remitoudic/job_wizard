"""Pick the best of several finished letters."""

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional

from app.services.cover_letter.letter_judge import LetterScore
from app.services.cover_letter.quality_checks import QualityIssue

logger = logging.getLogger(__name__)

Judge = Callable[[List[str]], Awaitable[List[LetterScore]]]


@dataclass
class Candidate:
    """A finished letter. `body` has no sign-off, `text` is what the user sees."""

    source: str
    body: str
    text: str
    usage: Optional[Dict[str, Any]] = None
    issues: List[QualityIssue] = field(default_factory=list)
    score: Optional[int] = None
    # Claims found in neither the job description nor the CV, shown to the user
    unverified_facts: List[str] = field(default_factory=list)

    @property
    def is_usable(self) -> bool:
        """True when nothing is seriously wrong with the letter."""
        return all(issue.is_minor for issue in self.issues)


@dataclass
class Selection:
    winner: Candidate
    # "only_choice", "judge", "rules" or "least_problems"
    reason: str


def _least_problems(candidates: List[Candidate]) -> Candidate:
    """Fewest serious problems first, then fewest problems, then fastest."""
    return min(
        candidates,
        key=lambda c: (sum(not i.is_minor for i in c.issues), len(c.issues)),
    )


async def select_letter(
    candidates: List[Candidate], judge: Optional[Judge], judge_timeout: float
) -> Selection:
    """
    Choose the primary letter. `candidates` are in order of arrival.

    Letters that fail a check lose against letters that pass. The judge ranks the
    rest. Without a usable judgement, the first letter that passed wins.
    """
    valid = [c for c in candidates if not c.issues]
    if not valid:
        return Selection(_least_problems(candidates), "least_problems")
    if len(valid) == 1:
        return Selection(valid[0], "only_choice")
    if judge:
        try:
            scores = await asyncio.wait_for(
                judge([c.body for c in valid]), timeout=judge_timeout
            )
            for candidate, score in zip(valid, scores, strict=True):
                candidate.score = score.total
            return Selection(max(valid, key=lambda c: c.score or 0), "judge")
        except Exception as e:
            for candidate in valid:
                candidate.score = None
            # The message could quote a letter, so only the type is logged.
            logger.warning(f"Letter judge unavailable: {type(e).__name__}")
    return Selection(valid[0], "rules")
