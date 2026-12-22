import html
import json
import re
from typing import Dict, List, Optional

from bs4 import BeautifulSoup

# ----------------------------
# Noise & footer filtering
# ----------------------------

# Patterns must match the whole line, so a requirement that merely mentions one of
# these topics ("experience with data protection law") is never dropped.
NOISE_PATTERNS = [
    r"show (more|less)",
    r"((read|view|see) )?(our )?"
    r"(privacy|data protection|cookie)( (policy|notice|statement|settings))?",
    r".*\bequal[- ]opportunity (employer|workplace)\b.*",
    r".*\bnyc local law\b.*",
    r".*\bcovey\b.*",
]
NOISE_PATTERN = re.compile("|".join(f"(?:{p})" for p in NOISE_PATTERNS), re.I)


# ----------------------------
# Section heading detection
# ----------------------------

# A line is a heading only when the whole line matches. Order matters: "About you"
# has to be tested before the generic "About <company>".
SECTION_HEADINGS = {
    "Requirements": (
        r"((job|key|minimum|basic|preferred|technical|your) )?"
        r"(requirements|qualifications|skills|profile)"
        r"|requirements (and|&) (skills|qualifications)|skills (and|&) (experience|qualifications)"
        r"|(about )?you|you are|you have|you bring|who you are|must[- ]haves?|nice to haves?"
        r"|what (you bring|you'll bring|you will bring|we expect|we're looking for|we are looking for)"
        r"|(ihr|dein|das) profil|profil|anforderungen|qualifikationen?|(über|ueber) dich"
        r"|(das|was) (bringst du mit|du mitbringst|sie mitbringen|bringen sie mit)"
        r"|(votre |le )?profil( recherché)?|compétences( requises)?"
        r"|requisitos|(tu )?perfil|qué buscamos"
    ),
    "Responsibilities": (
        r"((key|main|your|job) )?(responsibilities|duties|tasks|accountabilities)"
        r"|in this role|in this role,? you will|you will|what you('ll| will)( be)? do(ing)?|your mission"
        r"|((ihre|deine) )?(aufgaben|aufgabengebiet|tätigkeiten)"
        r"|(das|was) (erwartet dich|dich erwartet|sie erwartet|erwartet sie)"
        r"|(vos |les )?missions?|responsabilidades|(tus )?funciones"
    ),
    "Role": r"(about )?(the|this) (role|job|position|opportunity)|(job|role) (description|summary)",
    "Compensation": r"compensation|salary( range)?|pay( range)?|gehalt|rémunération|salaire|salario",
    "Benefits": (
        r"((our|your) )?(benefits|perks|rewards)|(benefits|perks) (and|&) (benefits|perks)"
        r"|(what )?we offer|wir bieten( dir| ihnen)?|(das|was) (bieten wir|wir bieten)"
        r"|(nos )?avantages|(qué )?ofrecemos|beneficios"
    ),
    "Location": r"(job |work )?location|standort|arbeitsort|lieu|ubicación",
    "Contract": r"(contract|employment)( type)?|vertragsart|type de contrat",
    "Company": (
        r"who we are|(about|über|ueber) (us|uns|the company|the team)|our (company|platform|mission)"
        r"|à propos( de nous)?|sobre nosotros"
        r"|about( [^\W\d][\w&.-]*){1,3}"
    ),
}
SECTION_PATTERNS = {
    section: re.compile(pattern, re.I) for section, pattern in SECTION_HEADINGS.items()
}

HTML_TAG_PATTERN = re.compile(
    r"</?(p|br|li|ul|ol|div|h[1-6]|strong|b|em|i|span|a)\b[^>]*>", re.I
)
HTML_BLOCK_PATTERN = re.compile(
    r"<(br|/p|/li|/div|/h[1-6]|ul|ol|/ul|/ol)\b[^>]*>", re.I
)
BULLET_PREFIX_PATTERN = re.compile(r"^(?:[•·▪◦‣*–-]\s+|[•·▪◦‣])")


TECH_PATTERN = re.compile(
    r"\b(Python|JavaScript|TypeScript|Go|C\+\+|Ruby|Postgres|React|Docker|Kubernetes|AWS|REST|GraphQL)\b",
    re.I,
)

_AMOUNT = r"\d[\d.,]*(?:\s?k\b)?"
_CURRENCY = r"(?:USD|EUR|GBP|CHF|[$€£])"
_PERIOD = r"(?:\s?(?:per|an?|pro|par|por|/)\s?(?:hour|day|month|year|annum|stunde|tag|monat|jahr|heure|mois|an|hora|mes|año)\b)"
# "$20 million" describes the business, not the pay.
_NOT_MILLIONS = r"(?![\d.,]*\s?(?:m|mio|mrd|bn|million|billion|millionen|milliarden)\b)"

# An amount only counts as pay with a currency or a pay period.
MONEY_PATTERN = re.compile(
    rf"{_CURRENCY}\s?{_AMOUNT}{_NOT_MILLIONS}(?:\s?[-–]\s?{_CURRENCY}?\s?{_AMOUNT})?{_PERIOD}?"
    rf"|(?<![\w.,]){_AMOUNT}(?:\s?[-–]\s?{_AMOUNT})?\s?{_CURRENCY}(?!\w){_PERIOD}?"
    rf"|(?<![\w.,]){_AMOUNT}(?:\s?[-–]\s?{_AMOUNT})?{_PERIOD}",
    re.I,
)


# ----------------------------
# Normalization
# ----------------------------


def strip_html(text: str) -> str:
    """Turn HTML (e.g. from JSON-LD) into plain text, one line per block element."""
    if "&lt;" in text and "<" not in text:
        text = html.unescape(text)
    if not HTML_TAG_PATTERN.search(text):
        return text
    text = HTML_BLOCK_PATTERN.sub(lambda m: f"\n{m.group(0)}", text)
    return BeautifulSoup(text, "html.parser").get_text()


def normalize(text: str) -> str:
    text = re.sub(r"[ \t\xa0]+", " ", strip_html(text))
    text = re.sub(r"\s*\n\s*", "\n", text)
    return text.strip()


def is_noise(line: str) -> bool:
    return bool(NOISE_PATTERN.fullmatch(line.strip(" .:")))


def detect_section(line: str) -> Optional[str]:
    """Return the section a heading line opens, or None when the line is content."""
    if BULLET_PREFIX_PATTERN.match(line):
        return None
    heading = line.replace("’", "'").strip(" #*_:?!.…")
    for section, pattern in SECTION_PATTERNS.items():
        if pattern.fullmatch(heading):
            return section
    return None


# ----------------------------
# Sectioning
# ----------------------------


def split_sections(text: str) -> Dict[str, List[str]]:
    sections: Dict[str, List[str]] = {"Overview": []}
    current = "Overview"

    for line in text.split("\n"):
        line = line.strip()
        if not line or is_noise(line):
            continue

        new = detect_section(line)
        if new:
            current = new
            sections.setdefault(current, [])
            continue

        # "Location: Berlin" files its value without opening a new section.
        label, separator, value = line.partition(":")
        labelled = detect_section(label) if separator and value.strip() else None
        sections.setdefault(labelled or current, []).append(
            value.strip() if labelled else line
        )

    return sections


# ----------------------------
# Bullet normalization
# ----------------------------


# German nouns are capitalised, so these abbreviations would look like sentence ends.
_NOT_ABBREVIATION = "".join(
    rf"(?<!\b{abbreviation}\.)" for abbreviation in ("Mio", "Mrd", "inkl", "bzw", "ggf")
)
SENTENCE_END_PATTERN = re.compile(
    rf"(?<=\w\w[.;]){_NOT_ABBREVIATION}\s+(?=[A-ZÀ-ÖØ-Þ])"
)


def to_bullets(lines: List[str]) -> List[str]:
    """One bullet per sentence. Short items such as "Kafka" are kept."""
    bullets = []
    for line in lines:
        line = BULLET_PREFIX_PATTERN.sub("", line)
        parts = SENTENCE_END_PATTERN.split(line)
        bullets.extend(p.strip() for p in parts if re.search(r"\w", p))
    return bullets


# ----------------------------
# Metadata extraction
# ----------------------------


def extract_metadata(text: str) -> Dict[str, str]:
    money = MONEY_PATTERN.search(text)
    tech = sorted(set(m.group(0) for m in TECH_PATTERN.finditer(text)))

    contract = "contract" if "contract" in text.lower() else "full-time"
    remote = "remote" if "remote" in text.lower() else "on-site"

    return {
        "compensation": money.group(0).strip() if money else None,
        "contract_type": contract,
        "work_mode": remote,
        "tech_stack": tech,
    }


# ----------------------------
# Markdown rendering
# ----------------------------


def render_markdown(sections: Dict[str, List[str]], meta: Dict[str, str]) -> str:
    md = []

    for title, lines in sections.items():
        if not lines:
            continue

        md.append(f"## {title}")
        for b in to_bullets(lines):
            md.append(f"- {b}")
        md.append("")

    md.append("## Metadata")
    for k, v in meta.items():
        if v:
            md.append(f"- {k}: {v}")

    return "\n".join(md)


# ----------------------------
# JSON rendering
# ----------------------------


def render_json(sections: Dict[str, List[str]], meta: Dict[str, str]) -> Dict:
    return {
        "sections": {
            title: to_bullets(lines) for title, lines in sections.items() if lines
        },
        "metadata": meta,
    }


# ----------------------------
# Public API
# ----------------------------


def normalize_job_post(raw: str) -> Dict[str, str]:
    clean = normalize(raw)
    sections = split_sections(clean)
    meta = extract_metadata(clean)

    return {
        "markdown": render_markdown(sections, meta),
        "json": json.dumps(render_json(sections, meta), indent=2),
    }
