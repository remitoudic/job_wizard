"""
Find claims in a letter that the job description and the CV do not support.

The check is deliberately simple and needs no LLM: it compares numbers, well-known
technologies and employer names. It cannot tell whether a fact was attributed to the
right job. The letter judge covers such cases.
"""

import re
from datetime import date
from typing import Iterable, List, Set

_NUMBER_WORDS = {
    2: "two zwei deux dos",
    3: "three drei trois tres",
    4: "four vier quatre cuatro",
    5: "five fünf cinq cinco",
    6: "six sechs seis",
    7: "seven sieben sept siete",
    8: "eight acht huit ocho",
    9: "nine neun neuf nueve",
    10: "ten zehn dix diez",
    11: "eleven elf onze once",
    12: "twelve zwölf douze doce",
}
_NUMBER_WORDS = {w: n for n, words in _NUMBER_WORDS.items() for w in words.split()}
_NUMBER_WORD = re.compile(rf"\b(?:{'|'.join(_NUMBER_WORDS)})\b", re.I)

_THOUSAND = r"k|thousand|tausend|mille|mil"
_MILLION = r"m|mio\.?|millions?|millionen|millones|millón"
_NUMBER = re.compile(
    r"(?<![\w.,/])(\d{1,3}(?:[ .,']\d{3})+|\d+)([.,]\d+)?(?![\d/])"
    rf"(?:[ -]?(?:({_THOUSAND})|({_MILLION}))\b)?"
    r"(\+?[ -]?(?:years?|jahren?|ans|années|años)\b)?",
    re.I,
)
_YEAR = re.compile(r"\b(?:19[5-9]\d|20\d\d)\b")

# Names that are unmistakable in running text ("Go" or "Excel at" would not be).
_TECHNOLOGIES = (
    "Python Java JavaScript TypeScript Kotlin Swift Rust Scala Ruby PHP Perl Django "
    "Flask FastAPI Rails Laravel Symfony Spring Angular React Vue Svelte Next.js "
    "Node.js Docker Kubernetes Terraform Ansible Jenkins GitLab GitHub AWS Azure GCP "
    "Kafka RabbitMQ Redis Postgres PostgreSQL MySQL MongoDB Elasticsearch Cassandra "
    "Snowflake Databricks Spark Hadoop Airflow dbt GraphQL gRPC TensorFlow PyTorch "
    "Pandas Tableau Power\u00a0BI Looker Grafana Prometheus Datadog Figma Photoshop "
    "InDesign AutoCAD Revit SolidWorks MATLAB SAP DATEV Salesforce HubSpot Zendesk "
    "Jira Confluence Shopify WordPress Scrum Kanban PRINCE2 Selenium Cypress"
).split(" ")
_TECHNOLOGIES = [name.replace("\u00a0", " ") for name in _TECHNOLOGIES]
_SAME_TECHNOLOGY = {"postgresql": "postgres"}

_NAME = r"([A-ZÀ-ÖØ-Þ][\w&'-]+)"
_EMPLOYER_PATTERNS = [
    re.compile(rf"\b[Aa]t {_NAME}"),
    re.compile(rf"\b[Cc]hez {_NAME}"),
    re.compile(
        r"\b(?:[Aa]ls|Zeit|Tätigkeit|Position|Stelle|Station|Rolle)\b"
        rf"[^.,;:]{{0,60}}?\bbei (?:der |dem )?{_NAME}"
    ),
    re.compile(
        r"\b(?:[Cc]omo|puesto|cargo|etapa|[Tt]rabaj\w+)\b"
        rf"[^.,;:]{{0,60}}?\ben {_NAME}"
    ),
]
_NOT_EMPLOYERS = {"ihnen", "ihrem", "ihrer", "interesse", "bedarf", "fragen"}


def _to_value(match: re.Match) -> float:
    whole = re.sub(r"\D", "", match[1])
    value = float(f"{whole}.{match[2][1:]}" if match[2] else whole)
    return value * (1_000 if match[3] else 1_000_000 if match[4] else 1)


def _source_numbers(text: str) -> Set[float]:
    digits = _NUMBER_WORD.sub(lambda m: str(_NUMBER_WORDS[m[0].lower()]), text)
    return {_to_value(m) for source in (text, digits) for m in _NUMBER.finditer(source)}


def _contains(name: str, text: str) -> bool:
    return bool(re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text))


def find_unsupported_facts(letter: str, sources: Iterable[str]) -> List[str]:
    """
    Return numbers, technologies and employers that appear in no source.

    `sources` are the job description, the CV and anything else the user provided.
    """
    source = "\n".join(filter(None, sources))
    lowered = source.lower()
    found: List[str] = []

    numbers = _source_numbers(source)
    years = [int(year) for year in _YEAR.findall(source)]
    # "9 years of experience" can be worked out from the dates in the CV.
    longest_career = date.today().year - min(years) if years else 0
    for match in _NUMBER.finditer(letter):
        value = _to_value(match)
        derived = bool(match[5]) and value <= longest_career
        if value > 1 and value not in numbers and not derived:
            found.append(match[0].strip())

    for name in _TECHNOLOGIES:
        base = _SAME_TECHNOLOGY.get(name.lower(), name.lower())
        if _contains(name, letter) and base not in lowered:
            found.append(name)

    for pattern in _EMPLOYER_PATTERNS:
        for match in pattern.finditer(letter):
            name = re.sub(r"['’]s$", "", match[1]).lower()
            if name not in lowered and name not in _NOT_EMPLOYERS:
                found.append(match[1])

    return list(dict.fromkeys(found))


def correction_prompt(prompt: str, facts: List[str]) -> str:
    """Ask for a new letter without the unsupported claims."""
    return (
        f"{prompt}\n\nCORRECTION: Your previous letter contained details that are not in "
        f"the material above: {', '.join(facts)}. Write the letter again. Use only "
        "facts from the material, and leave out anything you cannot find there."
    )
