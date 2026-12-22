"""
Style guide shared by every cover letter prompt.

Single-shot models and the CrewAI workflow both take their rules from here, so each
rule (salutation, length, signature, clichés) is defined exactly once.
"""

from dataclasses import dataclass
from typing import Optional, Tuple

# Requested length in words. The local model gets a shorter target for speed.
LETTER_WORDS = (240, 340)
LOCAL_LETTER_WORDS = (150, 250)


@dataclass(frozen=True)
class LanguageStyle:
    """Everything that differs between letter languages."""

    name: str
    salutation: str
    personal_salutation: str  # greets by full name, so it needs no gender
    sign_off: str
    tone: str
    banned_phrases: Tuple[str, ...]
    example: str


ENGLISH = LanguageStyle(
    name="British English",
    salutation="Dear Hiring Manager,",
    personal_salutation="Dear {name},",
    sign_off="Sincerely,",
    tone=(
        "Write in crisp, natural British English. Sound like an experienced "
        "professional talking to a peer: confident, concrete and warm."
    ),
    banned_phrases=(
        "delve",
        "testament to",
        "thrilled",
        "fast-paced environment",
        "hit the ground running",
        "perfect fit",
        "proven track record",
        "team player",
        "i am writing to express",
        "i am excited to apply",
    ),
    example="""Dear Hiring Manager,

TechFlow promises its customers that a payment is visible within seconds, and the Senior Software Engineer role is about keeping that promise while volumes grow. I have spent six years building Python services for exactly this kind of pressure, most recently at DataSystems, where slow batch jobs used to hide failed transactions until the next morning.

At DataSystems I led the move from a single legacy application to event-driven services on AWS. We started with the reconciliation module, because it caused most of the support tickets, and ran the old and new versions side by side for a month. Deployment time fell by 40%, and finance now sees mismatches within two minutes. I designed the message formats, wrote the core services in Python and agreed the rollout with three other teams.

That project also changed how I work with people. Several colleagues had never run a service in production, so I set up short weekly sessions in which we read incidents together and improved our alerts. Three junior developers now lead on-call shifts themselves, and the number of night-time pages has halved. I enjoy this part of the job as much as the architecture, and I would bring the same habit of explaining decisions openly to your platform team.

Your plan to open the payment platform to partners raises questions about limits, versioning and trust that I would like to help answer. I would welcome a conversation about where the platform stands today and what you need from this role in the first six months.""",
)

GERMAN = LanguageStyle(
    name="German (Deutsch)",
    salutation="Sehr geehrte Damen und Herren,",
    personal_salutation="Guten Tag {name},",
    sign_off="Mit freundlichen Grüßen",
    tone=(
        "Write in natural, formal German (Sie-Form) that follows modern "
        "Bewerbungsschreiben standards: confident, concrete and free of sentences "
        "that sound translated from English."
    ),
    banned_phrases=(
        "hiermit bewerbe ich mich",
        "mit großem interesse",
        "teamplayer",
        "hochmotiviert",
        "dynamisches umfeld",
        "dynamischen umfeld",
        "perfekt zu ihnen",
        "genau der richtige",
        "genau die richtige",
    ),
    example="""Sehr geehrte Damen und Herren,

Ihre Kundinnen und Kunden sollen eine Zahlung innerhalb von Sekunden sehen, auch wenn die Mengen weiter wachsen. Als Senior Softwareentwicklerin bei TechFlow möchte ich dazu beitragen, dass dieses Versprechen hält. Seit sechs Jahren entwickle ich Python-Dienste für solche Anforderungen, zuletzt bei DataSystems, wo langsame Nachtläufe fehlerhafte Buchungen lange verdeckt haben.

Bei DataSystems habe ich die Ablösung einer gewachsenen Altanwendung durch ereignisgesteuerte Dienste auf AWS geleitet. Wir begannen mit dem Zahlungsabgleich, weil er die meisten Supportanfragen verursachte, und betrieben alte und neue Lösung einen Monat lang parallel. Die Zeit für ein Deployment sank um 40 %, und die Buchhaltung erkennt Abweichungen heute nach zwei Minuten. Ich habe die Nachrichtenformate entworfen, die zentralen Dienste in Python geschrieben und die Einführung mit drei weiteren Teams abgestimmt.

Das Projekt hat auch unsere Zusammenarbeit verändert. Einige Kollegen hatten noch nie einen Dienst im laufenden Betrieb betreut. Deshalb habe ich kurze wöchentliche Treffen eingeführt, in denen wir Störungen gemeinsam auswerten und unsere Alarme verbessern. Drei jüngere Entwickler übernehmen die Rufbereitschaft inzwischen selbst, und die Zahl der nächtlichen Alarme hat sich halbiert. Entscheidungen offen zu erklären, ist mir ebenso wichtig wie eine saubere Architektur, und so möchte ich auch in Ihrem Plattformteam arbeiten.

Dass Sie die Zahlungsplattform für Partner öffnen, wirft Fragen zu Grenzwerten, Versionen und Vertrauen auf, an deren Lösung ich gerne mitwirke. Über die Gelegenheit, in einem persönlichen Gespräch mehr über den Stand der Plattform und Ihre Erwartungen an die ersten Monate zu erfahren, freue ich mich sehr.""",
)

FRENCH = LanguageStyle(
    name="French (Français)",
    salutation="Madame, Monsieur,",
    personal_salutation="Bonjour {name},",
    sign_off="Cordialement,",
    tone=(
        "Write in natural, formal French (vouvoiement) that follows the 'Vous, Moi, "
        "Nous' flow of a lettre de motivation: the company's challenge, the "
        "candidate's concrete achievements, then what they can build together."
    ),
    banned_phrases=(
        "c'est avec un grand intérêt",
        "vivement intéressé",
        "force de proposition",
        "dynamique et motivé",
        "parfaite adéquation",
        "je me permets de vous adresser",
        "environnement dynamique",
    ),
    example="""Madame, Monsieur,

Vos clients doivent voir un paiement en quelques secondes, même lorsque les volumes augmentent. Le poste d'ingénieure logiciel senior chez TechFlow consiste à tenir cette promesse, et c'est précisément ce type d'exigence qui guide mon travail depuis six ans. Chez DataSystems, mon employeur actuel, des traitements de nuit trop lents masquaient les transactions en échec jusqu'au lendemain.

J'y ai dirigé le remplacement d'une ancienne application par des services orientés événements sur AWS. Nous avons commencé par le rapprochement des paiements, à l'origine de la plupart des demandes d'assistance, et fait fonctionner les deux versions en parallèle pendant un mois. Le temps de déploiement a baissé de 40 %, et la comptabilité repère désormais un écart en deux minutes. J'ai conçu les formats de messages, écrit les principaux services en Python et préparé la mise en production avec trois autres équipes.

Ce projet a aussi changé notre manière de travailler ensemble. Plusieurs collègues n'avaient jamais suivi un service en production. J'ai donc instauré de courtes séances hebdomadaires pour analyser les incidents et améliorer nos alertes. Trois jeunes développeurs assurent aujourd'hui les astreintes en autonomie, et les alertes de nuit ont diminué de moitié.

Vous ouvrez maintenant votre plateforme à des partenaires, ce qui pose des questions de limites, de versions et de confiance. Je souhaite y répondre avec vos équipes, en associant mon expérience des paiements à votre connaissance du marché. Je serais heureuse d'échanger avec vous sur l'état actuel de la plateforme et sur vos priorités pour les premiers mois.""",
)

SPANISH = LanguageStyle(
    name="Spanish (Español)",
    salutation="Estimado equipo de selección:",
    personal_salutation="Buenos días, {name}:",
    sign_off="Un cordial saludo,",
    tone=(
        "Write in natural, formal Spanish (usted) that follows the standard of a "
        "carta de presentación: fluent, concrete and courteous."
    ),
    banned_phrases=(
        "me complace",
        "me dirijo a ustedes",
        "gran entusiasmo",
        "jugador de equipo",
        "encajo perfectamente",
        "entorno dinámico",
        "candidato ideal",
        "candidata ideal",
    ),
    example="""Estimado equipo de selección:

Sus clientes esperan ver un pago en cuestión de segundos, también cuando el volumen crece. El puesto de ingeniera de software sénior en TechFlow consiste en cumplir esa promesa, y a ese tipo de retos he dedicado los últimos seis años. En DataSystems, mi empresa actual, unos procesos nocturnos demasiado lentos ocultaban las transacciones fallidas hasta la mañana siguiente.

Allí dirigí la sustitución de una aplicación antigua por servicios basados en eventos en AWS. Empezamos por la conciliación de pagos, que generaba la mayoría de las incidencias, y mantuvimos las dos versiones en paralelo durante un mes. El tiempo de despliegue se redujo un 40 % y el equipo financiero detecta ahora cualquier diferencia en dos minutos. Diseñé los formatos de los mensajes, escribí los servicios principales en Python y coordiné la puesta en marcha con otros tres equipos.

El proyecto cambió también nuestra forma de trabajar. Varios compañeros nunca habían mantenido un servicio en producción, así que organicé sesiones semanales breves para analizar los fallos y mejorar las alertas. Hoy tres desarrolladores jóvenes se encargan de las guardias por su cuenta, y los avisos nocturnos se han reducido a la mitad. Explicar las decisiones con claridad me importa tanto como una buena arquitectura.

La apertura de su plataforma a socios externos plantea preguntas sobre límites, versiones y confianza que me gustaría ayudar a resolver. Agradecería la oportunidad de conversar con ustedes sobre la situación actual de la plataforma y sobre lo que esperan de este puesto en los primeros meses.""",
)

STYLES = {
    "english": ENGLISH,
    "german": GERMAN,
    "french": FRENCH,
    "spanish": SPANISH,
}


def get_style(language: str) -> LanguageStyle:
    """Return the style for a language, falling back to English."""
    return STYLES.get((language or "").strip().lower(), ENGLISH)


def get_salutation(language: str, contact_person: Optional[str] = None) -> str:
    style = get_style(language)
    if contact_person:
        return style.personal_salutation.format(name=contact_person)
    return style.salutation


def writing_rules(
    language: str,
    words: Tuple[int, int] = LETTER_WORDS,
    contact_person: Optional[str] = None,
) -> str:
    """The rules every letter has to follow, whichever workflow writes it."""
    style = get_style(language)
    salutation = get_salutation(language, contact_person)
    banned = ", ".join(f'"{phrase}"' for phrase in style.banned_phrases)
    return f"""1. LANGUAGE: Write the entire letter in {style.name}, whatever language the job description or CV uses. {style.tone}
2. BODY ONLY: Start with "{salutation}" and end with the closing paragraph. No header, address, date, sign-off, signature or candidate name. They are added automatically.
3. LENGTH: {words[0]} to {words[1]} words.
4. STRUCTURE: An opening that links the company's challenge to the candidate, one or two paragraphs with concrete proof, and a short closing that invites a conversation.
5. EVIDENCE: Use real employer names, technologies and numbers from the candidate's background. Never invent facts, and never mention missing skills.
6. STYLE: Flowing paragraphs with varied sentences. Do not start paragraphs with fillers such as "Furthermore", and do not end each one by repeating how it suits the company.
7. BANNED PHRASES: {banned}.
8. FORMAT: Plain text only. No Markdown, bullet points, placeholders or comments."""


def style_example(language: str) -> str:
    """A model letter in the target language."""
    return (
        "EXAMPLE of the expected tone and structure. The person, companies and "
        "numbers in it are invented: never copy its content.\n"
        "--- EXAMPLE START ---\n"
        f"{get_style(language).example}\n"
        "--- EXAMPLE END ---"
    )


def sign_letter(body: str, language: str, user_name: str = "") -> str:
    """Append the sign-off and name to a finished letter body."""
    # The frontend replaces "[Your Name]" when the name is entered later.
    return f"{body}\n\n{get_style(language).sign_off}\n\n{user_name or '[Your Name]'}"
