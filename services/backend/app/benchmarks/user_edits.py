"""
Show how much users change the letters they pick, per model.

    python -m app.benchmarks.user_edits

Reads the application database. Prints counts and averages, never letter text.
"""

import difflib
import re
import statistics
from typing import Any, Dict, Iterable, List, Optional, Tuple

# Until issue #19 the frontend saved these fixed names, and the edited text instead
# of the generated one. Such records say nothing about user edits.
LEGACY_MODEL_NAMES = {"gpt-4o", "llama-3.2-1b"}


def find_selected_letter(
    generated: Iterable[Dict[str, Any]], final: Dict[str, Any]
) -> Optional[Dict[str, Any]]:
    """Return the generated letter a final letter is based on, if it is certain."""
    if final.get("model") in LEGACY_MODEL_NAMES:
        return None
    matches = [
        letter
        for letter in generated
        if letter.get("model") == final.get("model")
        and letter.get("timestamp") == final.get("timestamp")
    ]
    return matches[0] if len(matches) == 1 else None


def kept_share(generated: str, final: str) -> float:
    """Share of the text that stayed the same, from 0.0 to 1.0, word by word."""
    before, after = [
        re.sub(r"\[Your Name\]", "", text).split() for text in (generated, final)
    ]
    if not before and not after:
        return 1.0
    return difflib.SequenceMatcher(None, before, after, autojunk=False).ratio()


def summarize_edits(
    pairs: Iterable[Tuple[List[Dict[str, Any]], Dict[str, Any]]],
) -> Dict[str, Dict[str, float]]:
    """Aggregate (generated letters, final letter) pairs per model."""
    shares: Dict[str, List[float]] = {}
    for generated, final in pairs:
        selected = find_selected_letter(generated or [], final or {})
        if selected and (final.get("body") or "").strip():
            share = kept_share(selected.get("letter", ""), final["body"])
            shares.setdefault(selected["model"], []).append(share)
    return {
        model: {"letters": len(values), "kept": round(statistics.mean(values), 3)}
        for model, values in sorted(shares.items())
    }


def main() -> None:
    from sqlmodel import Session, select

    from app.core.db import engine
    from database_pkg.models import Application, GeneratedLetter

    with Session(engine) as session:
        rows = session.exec(
            select(
                GeneratedLetter.generated_letters, Application.cover_letter_final
            ).join(Application, Application.generated_letter_id == GeneratedLetter.id)  # type: ignore[arg-type]
        ).all()
    summary = summarize_edits(rows)
    for model, data in summary.items():
        print(f"{model:<50}{data['letters']:>6.0f} letters  {data['kept']:.0%} kept")
    if not summary:
        print("No comparable letters yet.")


if __name__ == "__main__":
    main()
