"""
Style Guide Unit Tests (issue #18)

Single-shot models and CrewAI must follow the same rules in every language.
"""

import re
from unittest.mock import MagicMock, patch

import pytest

from app.services.cover_letter.crewai_workflow import run_crewai_generation
from app.services.cover_letter.llm_service import LLMService
from app.services.cover_letter.style_guide import (
    LETTER_WORDS,
    LOCAL_LETTER_WORDS,
    STYLES,
    get_style,
    sign_letter,
    style_example,
    writing_rules,
)
from app.services.platform.agents import create_writing_agent

LANGUAGES = list(STYLES)


@pytest.mark.parametrize("language", LANGUAGES)
def test_example_follows_its_own_rules(language):
    style = STYLES[language]
    assert style.example.startswith(f"{style.salutation}\n\n")
    assert LETTER_WORDS[0] <= len(style.example.split()) <= LETTER_WORDS[1]
    assert style.example.endswith(".")
    lowered = style.example.lower()
    assert [p for p in style.banned_phrases if p in lowered] == []
    assert not re.search(r"[\[\]*#]", style.example)


@pytest.mark.parametrize("language", LANGUAGES)
def test_cleaning_keeps_the_example_and_removes_our_sign_off(language):
    example = STYLES[language].example
    cleaned = LLMService.clean_model_output(sign_letter(example, language, "Ana Ruiz"))
    assert cleaned == example


@pytest.mark.parametrize("language", LANGUAGES)
def test_banned_phrases_are_lower_case_for_matching(language):
    for phrase in STYLES[language].banned_phrases:
        assert phrase == phrase.lower()


def test_unknown_language_falls_back_to_english():
    assert get_style("klingon") is STYLES["english"]
    assert get_style(None) is STYLES["english"]
    assert get_style(" German ") is STYLES["german"]


def test_sign_letter_uses_the_placeholder_known_to_the_frontend():
    assert sign_letter("Hallo.", "german") == (
        "Hallo.\n\nMit freundlichen Grüßen\n\n[Your Name]"
    )


def test_rules_state_the_requested_length_once():
    rules = writing_rules("english", LOCAL_LETTER_WORDS)
    assert "150 to 250 words" in rules
    assert len(re.findall(r"\bwords\b", rules)) == 1


def test_system_prompt_has_no_rules_of_its_own():
    agent = create_writing_agent("local-model", is_remote=False)
    prompt = " ".join(agent._system_prompts)
    assert prompt
    for term in ("signature", "words", "sincerely", "dear"):
        assert term not in prompt.lower()


@pytest.mark.parametrize("language", LANGUAGES)
def test_crewai_uses_the_shared_rules(language):
    crew = MagicMock()
    crew.kickoff.return_value = "Letter."
    with (
        patch(
            "app.services.cover_letter.crewai_workflow.Crew", return_value=crew
        ) as crew_class,
        patch("app.services.cover_letter.crewai_workflow.Agent"),
        patch("app.services.cover_letter.crewai_workflow.Task") as task,
        patch("app.services.cover_letter.crewai_workflow.get_llm_for_agent"),
        patch(
            "app.services.cover_letter.crewai_workflow.get_candidate_configs",
            return_value=[{"name": "groq", "model_1": "m", "api_key": "k"}],
        ),
    ):
        run_crewai_generation("Job", "Engineer", "Acme", [], language=language)

    crew_class.assert_called_once()
    drafting, polishing = [
        call.kwargs["description"] for call in task.call_args_list[1:]
    ]
    assert writing_rules(language) in drafting
    assert writing_rules(language) in polishing


def test_example_block_warns_against_copying():
    assert "never copy its content" in style_example("french")
