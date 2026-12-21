"""Meeting templates: how the notes are grouped and which words Whisper should expect.

``sections`` are the headings the extracted notes are sorted into (reduce.assign_sections).
The extraction prompt itself is the same for every template: with a topic hint such as
"cover legal assessment and risks" in it, qwen2.5:3b wrote the hint back as a finding
(measured on a meeting that had nothing legal in it). ``vocabulary`` is passed to faster-whisper as
``hotwords``, which only biases decoding and never inserts text by itself.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from meeting_agent.config import Settings

GENERAL = "general"


@dataclass(frozen=True)
class Template:
    key: str
    icon: str  # material icon name
    sections: dict[str, dict[str, str]] = field(default_factory=dict)  # lang -> {id: title}
    vocabulary: dict[str, str] = field(default_factory=dict)


TEMPLATES: dict[str, Template] = {
    GENERAL: Template(GENERAL, "groups"),
    "sprint": Template(
        "sprint",
        "code",
        sections={
            "tr": {
                "done": "Tamamlananlar",
                "progress": "Devam edenler ve plan",
                "blockers": "Engeller ve hatalar",
            },
            "en": {
                "done": "Done",
                "progress": "In progress and plan",
                "blockers": "Blockers and bugs",
            },
        },
        vocabulary={
            "tr": "sprint, backlog, deploy, API, pull request, test, bug, release, staging, "
            "refactor, commit, backend, frontend",
            "en": "sprint, backlog, deploy, API, pull request, bug, release, staging, refactor",
        },
    ),
    "client": Template(
        "client",
        "handshake",
        sections={
            "tr": {
                "needs": "İhtiyaç ve istekler",
                "concerns": "Soru ve itirazlar",
                "terms": "Fiyat, süre ve verilen sözler",
            },
            "en": {
                "needs": "Needs and requests",
                "concerns": "Questions and objections",
                "terms": "Price, timing and promises",
            },
        },
        vocabulary={
            "tr": "teklif, sözleşme, fatura, KDV, iskonto, demo, lisans, teslimat, revizyon, "
            "destek paketi",
            "en": "quote, contract, invoice, VAT, discount, demo, licence, delivery, revision",
        },
    ),
    "legal": Template(
        "legal",
        "gavel",
        sections={
            "tr": {
                "facts": "Olay ve talepler",
                "risks": "Değerlendirme ve riskler",
                "documents": "Belgeler ve süreler",
            },
            "en": {
                "facts": "Facts and claims",
                "risks": "Assessment and risks",
                "documents": "Documents and deadlines",
            },
        },
        vocabulary={
            "tr": "KVKK, vekaletname, dava, dilekçe, ihtarname, arabuluculuk, tazminat, fesih, "
            "bilirkişi, icra, sözleşme, açık rıza",
            "en": "GDPR, power of attorney, lawsuit, petition, notice, mediation, damages, "
            "termination, expert witness, consent",
        },
    ),
}


def get_template(key: str | None) -> Template:
    return TEMPLATES.get(key or GENERAL, TEMPLATES[GENERAL])


def apply_template(settings: Settings, key: str | None, terms: str | None = None) -> Settings:
    """A copy of ``settings`` for one meeting; ``terms`` are the user's own words (names,
    products), placed first because faster-whisper truncates a long list at the end."""
    template = get_template(key)
    s = settings.model_copy(deep=True)
    s.analysis.template = template.key
    lang = s.whisper.language or s.ui_language
    words = [(terms or "").strip(" ,"), template.vocabulary.get(lang, "")]
    own = s.whisper.hotwords
    s.whisper.hotwords = ", ".join(w for w in [own or "", *words] if w) or None
    return s
