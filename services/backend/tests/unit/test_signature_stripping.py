"""
Signature Stripping Unit Tests (issue #15)

`clean_model_output` removes signatures written by the model. It must never cut a
letter because a sign-off word appears inside the text.
"""

import pytest

from app.services.cover_letter.llm_service import LLMService

LETTER = (
    "Dear Hiring Manager,\n\n"
    "I led the migration at Acme.\n\n"
    "{middle}\n\n"
    "I would welcome a conversation."
)


@pytest.mark.parametrize(
    "middle",
    [
        "I sincerely believe this fits your roadmap.",
        "Sincerely believing in open source, I maintain two libraries.",
        "I respectfully challenge assumptions in design reviews.",
        "Respectfully challenging assumptions is part of my work.",
        "J'ai collaboré cordialement avec des équipes réparties.",
        "He trabajado atentamente con clientes de toda Europa.",
        "Ich habe viele Grüße aus der Community erhalten.",
        "Dans l'attente de votre réponse, je vous prie d'agréer mes salutations.",
    ],
)
def test_sign_off_words_inside_the_text_keep_the_letter(middle):
    text = LETTER.format(middle=middle)
    assert LLMService.clean_model_output(text) == text


@pytest.mark.parametrize(
    "signature",
    [
        "Sincerely,\nJane Smith",
        "Yours sincerely,\n\n[Your Name]",
        "Yours faithfully,\nJane Smith",
        "Kind regards,\nJane Smith\n+44 20 0000 0000\njane@example.com",
        "Best regards, Jane van der Berg",
        "SINCERELY,\nJANE SMITH",
        "Mit freundlichen Grüßen\n\nMax Mustermann",
        "Viele Grüße aus Berlin\nMax Mustermann",
        "Cordialement,\nJean Dupont",
        "Bien cordialement,\nJean Dupont",
        "Je vous prie d'agréer, Madame, Monsieur, l'expression de mes "
        "salutations distinguées.\n\nJean Dupont",
        "Veuillez agréer, Madame, Monsieur, mes salutations distinguées.\nJean Dupont",
        "Atentamente,\nAna García",
        "Un cordial saludo,\n\n[Su nombre]",
    ],
)
def test_real_signatures_are_removed(signature):
    body = LETTER.format(middle="I sincerely believe this fits your roadmap.")
    assert LLMService.clean_model_output(f"{body}\n\n{signature}") == body


def test_cleaning_twice_changes_nothing():
    text = LETTER.format(middle="I sincerely believe this.") + "\n\nSincerely,\nJane"
    once = LLMService.clean_model_output(text)
    assert LLMService.clean_model_output(once) == once
