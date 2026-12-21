"""Output-quality rules added after reviewing real qwen2.5:3b output in the UI."""

from __future__ import annotations

from pathlib import Path

import pytest

from meeting_agent.analyze.chunking import make_windows
from meeting_agent.analyze.evidence import snap_to_text
from meeting_agent.analyze.extract import ground_window
from meeting_agent.analyze.reduce import clean_summary, drop_decision_copies
from meeting_agent.export import duration_text, session_title, to_markdown
from meeting_agent.schemas import (
    ActionItem,
    Decision,
    LLMActionItem,
    LLMDecision,
    LLMWindowOutput,
    MeetingAnalysis,
    RejectedItem,
    Segment,
    Transcript,
)
from meeting_agent.text import find_due, is_negative


@pytest.mark.parametrize(
    ("text", "negative"),
    [
        ("Karanlık modu bu sürüme almıyoruz", True),
        ("Karanlık mod bu sürüme alındı", False),
        ("tarih vermeyelim", True),
        ("Bütçe değişmeyecek", True),
        ("bu sürüm için şart değil", True),
        ("Kaan gelmedi", True),
        ("ödeme yok", True),
        # verbal nouns with case endings are not negations
        ("Güncellemeyi yaptık", False),
        ("E-posta doğrulamayı bitiririm", False),
        ("toplantıya başlamaya karar verdik", False),
        ("Mağaza açıklamasını hazırla", False),
        ("We won't ship it", True),
        ("We ship it", False),
    ],
)
def test_is_negative(text, negative):
    assert is_negative(text) is negative


@pytest.mark.parametrize(
    ("text", "due"),
    [
        ("28 Aralığa kadar bitireceğim", "28 Aralığa kadar"),
        ("Pazartesi öğlene kadar hazır olur", "Pazartesi öğlene kadar"),
        ("Cuma sabahı test ederim", "Cuma sabahı"),
        ("Önümüzdeki pazartesiye kadar kurarım", "Önümüzdeki pazartesiye kadar"),
        ("Raporu yarın gönderirim", "yarın"),
        ("15 Ocak'ta yayındayız", "15 Ocak'ta"),
        ("pazarlama planını hazırlarım", None),
        ("Bu ay maliyetler yüzde yirmi arttı", None),
        ("Hata takip listesini çıkarırım", None),
    ],
)
def test_find_due_tr(text, due):
    assert find_due(text, "tr") == due


def test_find_due_en():
    assert find_due("I'll send it by Friday", "en") == "by Friday"
    assert find_due("no date here", "en") is None


def test_snap_to_text_only_replaces_fuzzy_words():
    ctx = "28 Aralığa kadar bitireceğim. Pazartesiye kadar kurarım."
    assert snap_to_text("28 Aralığı", ctx, 80) == "28 Aralığa"
    assert snap_to_text("Pazartesi", ctx, 80) == "Pazartesi"  # prefix match keeps wording


def _window(lines: list[str]) -> object:
    segs = [Segment(start=i * 5, end=i * 5 + 5, text=x) for i, x in enumerate(lines)]
    return make_windows(Transcript(duration=len(lines) * 5, segments=segs), 6, 30)[0]


def test_lost_negation_falls_back_to_quote():
    w = _window(["Karanlık modu bu sürüme almıyoruz.", "Tamam."])
    raw = LLMWindowOutput(
        decisions=[
            LLMDecision(
                evidence_quote="Karanlık modu bu sürüme almıyoruz",
                text="Karanlık mod bu sürüme alındı",
            )
        ]
    )
    wa = ground_window(w, raw, 80, "tr")
    assert wa.decisions[0].text == "Karanlık modu bu sürüme almıyoruz"
    assert any(r.reason.startswith("negation lost") for r in wa.rejected)


def test_due_taken_from_evidence_and_line_marker_owner_dropped():
    w = _window(["Mağaza açıklamasını ben hazırlayacağım.", "28 Aralığa kadar bitireceğim."])
    raw = LLMWindowOutput(
        action_items=[
            LLMActionItem(
                evidence_quote="28 Aralığa kadar bitireceğim",
                task="Mağaza açıklamasını hazırla",
                owner="L2",
                due=None,
            )
        ]
    )
    a = ground_window(w, raw, 80, "tr").action_items[0]
    assert a.owner is None
    assert a.due == "28 Aralığa kadar"


def test_drop_decision_copies():
    d = Decision(
        text="Yayın ocakta", evidence_quote="yayın tarihini ocak olarak planlayalım", timestamp=99
    )
    copy = ActionItem(
        task="Yayın tarihini belirle",
        evidence_quote="Yayın tarihini ocak olarak planlayalım",
        timestamp=99,
    )
    real = ActionItem(
        task="Yayın tarihini belirle",
        owner="Onur",
        evidence_quote="Yayın tarihini ocak olarak planlayalım",
        timestamp=99,
    )
    kept, dropped = drop_decision_copies([d], [copy, real])
    assert kept == [real] and dropped == [copy]


def test_clean_summary_turns_lists_into_one_paragraph():
    raw = (
        "**Konuşulanlar:**\nKullanıcı girişi konuşuldu\n\n**Kararlar:**\n"
        "- Ücretsiz bildirim servisi kullanılacak\n- Karanlık mod bu sürüme alınmayacak\n"
        "Toplantıda kullanıcı girişi konuşuldu."
    )
    out = clean_summary(raw)
    assert "\n" not in out and "**" not in out and "Kararlar" not in out
    assert out.startswith("Kullanıcı girişi konuşuldu.")
    assert out.count("girişi konuşuldu") == 1  # restated sentence dropped


def test_session_title_and_duration(tmp_path: Path):
    rec = tmp_path / "20261216-153000"
    rec.mkdir()
    up = tmp_path / "toplanti_karisik-46d4f9e9"
    up.mkdir()
    assert session_title(rec, "tr") == "Kayıt 15:30"
    assert session_title(up, "tr") == "Toplanti karisik"
    assert duration_text(114, "tr") == "1 dk 54 sn"
    assert duration_text(None, "tr") is None


def test_markdown_shows_meta_and_dashes():
    a = MeetingAnalysis(
        summary="Kısa özet.",
        action_items=[
            ActionItem(task="Raporu hazırla", evidence_quote="raporu hazırlarım", timestamp=65)
        ],
        duration=125,
    )
    md = to_markdown(a, title="Planlama", date="16 Aralık 2026, 15:30")
    assert md.startswith("# Planlama")
    assert "📅 16 Aralık 2026, 15:30 · ⏱️ 2 dk 5 sn" in md
    assert "| 1 | Raporu hazırla | — | — | 01:05 |" in md


def test_rejected_rows_are_translated_and_deduplicated():
    pytest.importorskip("fastapi")
    from meeting_agent.api.views import rejected_rows

    item = RejectedItem(
        kind="owner", reason="line marker instead of a name", data={"owner": "L27", "task": "X"}
    )
    rows = rejected_rows([item, item], "tr")
    assert rows == [
        {"kind": "Sorumlu", "content": "L27 (X)", "reason": "İsim yerine satır numarası yazılmış"}
    ]
