"""Fact Check Unit Tests (issue #21)."""

from datetime import date

import pytest

from app.benchmarks.evaluate_letters import load_cases
from app.services.cover_letter.fact_check import (
    correction_prompt,
    find_unsupported_facts,
)
from app.services.cover_letter.style_guide import STYLES

CV = """Senior Engineer at Northwind Freight (2017 to now)
Kafka pipeline with 900k events per day, delay cut from 12 hours to 3 minutes.
Errors fell from 2.1% to 0.6%. Led five people. Budget of 2 million euros.
Skills: Python, PostgreSQL"""


def _check(letter):
    return find_unsupported_facts(letter, [CV])


@pytest.mark.parametrize(
    "letter",
    [
        "I handled 900,000 events per day.",
        "Ich habe 900.000 Ereignisse pro Tag verarbeitet.",
        "J'ai traité 900 000 événements.",
        "Errors fell to 0.6% from 2,1 %.",
        "I led 5 people and a budget of €2m.",
        "I led a team of five and won one award.",
        "I use Postgres and Python daily.",
        "At Northwind Freight, I cut the delay to 3 minutes.",
        "Als Ingenieur bei Northwind habe ich viel gelernt.",
        "Über Fragen bei Interesse freue ich mich.",
        "I am available 24/7.",
    ],
)
def test_supported_facts_pass(letter):
    assert _check(letter) == []


@pytest.mark.parametrize(
    "letter, facts",
    [
        ("I cut costs by 45%.", ["45"]),
        ("I handled 900 events.", ["900"]),
        ("I run Kubernetes and Python.", ["Kubernetes"]),
        ("At Google, I led 5 people.", ["Google"]),
        ("Chez Renault, j'ai dirigé une équipe.", ["Renault"]),
        ("Als Entwicklerin bei Siemens habe ich gelernt.", ["Siemens"]),
        ("Trabajé como ingeniera en Telefónica.", ["Telefónica"]),
        ("I led 40 people. Those 40 people grew.", ["40"]),
    ],
)
def test_invented_facts_are_found(letter, facts):
    assert _check(letter) == facts


def test_years_of_experience_may_be_derived_from_dates():
    career = date.today().year - 2017
    assert _check(f"I have {career} years of experience.") == []
    assert _check(f"Ich habe {career} Jahre Erfahrung.") == []
    assert _check(f"I have {career + 30} years of experience.") != []


def test_facts_from_the_job_are_not_flagged():
    letter = "At LogiFlow, I want to help you serve 40 cities with Terraform."
    job = "LogiFlow serves 40 cities. Our stack: Terraform."
    assert find_unsupported_facts(letter, [job, CV]) == []


@pytest.mark.parametrize("case", load_cases(), ids=lambda case: case["id"])
def test_cv_text_is_supported_by_itself(case):
    assert find_unsupported_facts(case["cv"], [case["cv"]]) == []


@pytest.mark.parametrize("language", list(STYLES))
def test_copying_the_style_example_is_detected(language):
    assert "40" in " ".join(_check(STYLES[language].example))


def test_correction_names_the_claims():
    prompt = correction_prompt("PROMPT", ["Google", "45"])
    assert prompt.startswith("PROMPT\n\n")
    assert "Google, 45" in prompt
