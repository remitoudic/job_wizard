"""Read a CV that the user has saved in the profile (structured JSON)."""

import json
from dataclasses import dataclass, field
from typing import Any, Dict, Optional


@dataclass
class StoredCV:
    text: str
    skills: str = ""
    contact: Dict[str, Any] = field(default_factory=dict)


def read_stored_cv(context_text: Optional[str]) -> Optional[StoredCV]:
    """Return the CV as compact text, or None when it is not a stored CV."""
    try:
        cv = json.loads(context_text or "")
        if not isinstance(cv, dict) or "contact" not in cv:
            return None

        lines = []
        if cv.get("summary"):
            lines.append(f"Summary: {cv['summary']}\n")

        if cv.get("experiences"):
            lines.append("Experience:")
            for exp in cv["experiences"]:
                desc = (exp.get("description") or "").strip()
                lines.append(
                    f"- {exp.get('title', 'Role')} at {exp.get('company', 'Company')} "
                    f"({exp.get('start_date', '')} to {exp.get('end_date', '')})"
                )
                if desc:
                    lines.append(f"  {desc}")
            lines.append("")

        if cv.get("education"):
            lines.append("Education:")
            for edu in cv["education"]:
                lines.append(
                    f"- {edu.get('degree', '')} in {edu.get('field_of_study', '')} "
                    f"from {edu.get('institution', '')}"
                )
            lines.append("")

        return StoredCV(
            text="\n".join(lines),
            skills=", ".join(cv.get("skills") or []),
            contact=cv.get("contact") or {},
        )
    except Exception:
        return None  # Uploaded text, or an unknown structure: use it as it is
