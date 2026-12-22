"""
Job Description Normalizer Unit Tests (issue #16)

The normalizer groups a scraped job post into sections. These tests make sure it
never drops requirements or responsibilities while doing so.
"""

import json

import pytest

from app.services.cover_letter.job_description_normalizer import (
    detect_section,
    extract_metadata,
    is_noise,
    normalize_job_post,
)

ENGLISH_POST = """About the role
You will design event pipelines in Kafka processing 2M events per day.
5+ years of experience with Python and Django
Strong knowledge of Postgres and system design
You are comfortable owning services end to end
Experience building recruitment software is a plus
Remote within Germany"""

GERMAN_POST = """Über uns
Wir entwickeln Software für 2 Mio. Kunden.
Deine Aufgaben
Du entwickelst Schnittstellen mit Python und FastAPI
Dein Profil:
• Mehrjährige Erfahrung mit Datenschutz und Data Protection
• Kafka
Wir bieten
65.000 - 75.000 € pro Jahr und Remote-Arbeit"""


def _sections(raw: str) -> dict:
    return json.loads(normalize_job_post(raw)["json"])["sections"]


def test_issue_example_keeps_every_content_line():
    markdown = normalize_job_post(ENGLISH_POST)["markdown"]
    for line in ENGLISH_POST.split("\n")[1:]:
        assert line in markdown
    assert "compensation" not in markdown


def test_german_post_keeps_content_and_groups_sections():
    sections = _sections(GERMAN_POST)
    assert sections["Company"] == ["Wir entwickeln Software für 2 Mio. Kunden."]
    assert sections["Responsibilities"] == [
        "Du entwickelst Schnittstellen mit Python und FastAPI"
    ]
    assert sections["Requirements"] == [
        "Mehrjährige Erfahrung mit Datenschutz und Data Protection",
        "Kafka",
    ]
    assert sections["Benefits"] == ["65.000 - 75.000 € pro Jahr und Remote-Arbeit"]


@pytest.mark.parametrize(
    "line, section",
    [
        ("Requirements", "Requirements"),
        ("**Requirements:**", "Requirements"),
        ("About you", "Requirements"),
        ("What you’ll do", "Responsibilities"),
        ("About the role", "Role"),
        ("About Acme Labs", "Company"),
        ("Votre profil", "Requirements"),
        ("Requisitos:", "Requirements"),
        ("You will lead a team", None),
        ("5+ years of experience with Python", None),
        ("Remote within Germany", None),
        ("About 5 years of experience", None),
        ("- Skills", None),
    ],
)
def test_detect_section_only_matches_whole_headings(line, section):
    assert detect_section(line) == section


def test_labelled_values_are_kept():
    sections = _sections("Requirements: Python, Django\nLocation: Berlin")
    assert sections == {"Requirements": ["Python, Django"], "Location": ["Berlin"]}


@pytest.mark.parametrize(
    "line, noise",
    [
        ("Show more", True),
        ("Read our privacy policy", True),
        ("We are an equal opportunity employer and value diversity.", True),
        ("Experience building recruitment software", False),
        ("Knowledge of data protection law (GDPR)", False),
        ("Send questions to jobs@example.com", False),
    ],
)
def test_noise_filter_keeps_requirements(line, noise):
    assert is_noise(line) is noise


@pytest.mark.parametrize(
    "text, expected",
    [
        ("processing 2M events per day", None),
        ("5+ years of experience, 40 hours per week", None),
        ("We raised $20 million last year", None),
        ("We raised €5M last year", None),
        ("Salary: $120,000 - $150,000 per year", "$120,000 - $150,000 per year"),
        ("Pay is 60k EUR", "60k EUR"),
        ("65.000 € pro Jahr", "65.000 € pro Jahr"),
        ("45 per hour", "45 per hour"),
    ],
)
def test_compensation_needs_currency_or_pay_period(text, expected):
    assert extract_metadata(text)["compensation"] == expected


def test_html_description_is_split_into_lines():
    raw = (
        "<p><strong>Requirements</strong></p><ul><li>5 years of <b>Python</b></li>"
        "<li>You will own services</li></ul>"
    )
    assert _sections(raw) == {
        "Requirements": ["5 years of Python", "You will own services"]
    }


def test_sentences_split_without_breaking_abbreviations():
    sections = _sections("You know brokers, e.g. Kafka. You write tests.")
    assert sections["Overview"] == [
        "You know brokers, e.g. Kafka.",
        "You write tests.",
    ]
