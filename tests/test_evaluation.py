from __future__ import annotations

from pathlib import Path

import pytest

from fake_llm import ScriptedLLM
from meeting_agent.analyze import analyze_transcript
from meeting_agent.evaluation import (
    GoldFile,
    GoldItem,
    aggregate,
    f1,
    find_cases,
    load_case,
    match_items,
    score_case,
)
from meeting_agent.schemas import ActionItem

EXAMPLES = Path(__file__).parents[1] / "eval" / "examples"


def pred(task: str, owner: str | None = None, due: str | None = None) -> ActionItem:
    return ActionItem(task=task, owner=owner, due=due, evidence_quote="x")


def test_match_is_one_to_one_and_thresholded():
    gold = [GoldItem(task="Raporu hazırla"), GoldItem(task="Sunumu yap")]
    preds = [pred("Raporu hazırla"), pred("Raporu hazırlamak"), pred("Bütçeyi onayla")]
    matches, missed, extra = match_items(gold, preds, threshold=60)
    assert [(m.gold.task, m.pred.task) for m in matches] == [("Raporu hazırla", "Raporu hazırla")]
    assert [g.task for g in missed] == ["Sunumu yap"]
    assert [p.task for p in extra] == ["Raporu hazırlamak", "Bütçeyi onayla"]


def test_owner_due_comparison_tolerates_suffixes_and_nulls():
    gold = [GoldItem(task="Testi bitir", owner="Elif", due="cuma")]
    (m,), _, _ = match_items(gold, [pred("testi bitir", owner="elif", due="cumaya")])
    assert m.owner_ok and m.due_ok
    (m,), _, _ = match_items(gold, [pred("testi bitir", owner=None, due="cuma")])
    assert not m.owner_ok
    gold_null = [GoldItem(task="Testi bitir")]
    (m,), _, _ = match_items(gold_null, [pred("testi bitir")])
    assert m.owner_ok and m.due_ok


def test_metrics_and_aggregate():
    r1 = score_case(
        "a",
        GoldFile(action_items=[GoldItem(task="Raporu hazırla"), GoldItem(task="Sunumu yap")]),
        [pred("Raporu hazırla"), pred("Bütçeyi onayla")],
    )
    assert (r1.precision, r1.recall) == (0.5, 0.5)
    r2 = score_case("b", GoldFile(action_items=[GoldItem(task="X görevi")]), [])
    assert r2.precision is None and r2.recall == 0.0
    total = aggregate([r1, r2])
    assert total["true_positives"] == 1
    assert total["precision"] == pytest.approx(0.5)
    assert total["recall"] == pytest.approx(1 / 3)
    assert f1(None, 0.5) is None and f1(0.0, 0.0) == 0.0


def test_example_cases_are_valid():
    cases = find_cases(EXAMPLES)
    assert {c.name for c in cases} == {"sprint_tr", "tts_tr"}
    for c in cases:
        gold, _, ref = load_case(c)
        assert gold.action_items and ref is not None and ref.segments
    assert load_case(EXAMPLES / "tts_tr")[1].audio == "audio.wav"


def test_sprint_example_scored_with_scripted_llm(settings, tmp_path):
    gold, _, ref = load_case(EXAMPLES / "sprint_tr")
    analysis, _ = analyze_transcript(ref, settings, ScriptedLLM(), tmp_path / "out")
    res = score_case("sprint_tr", gold, analysis.action_items)
    # scripted model: all 4 real tasks + 1 deferred one ("metinleri sadeleştir")
    assert (res.gold, res.predicted, res.tp) == (4, 5, 4)
    assert [p.task for p in res.extra] == ["Hata mesajı metinlerini sadeleştir"]
    assert res.owner_accuracy == 1.0
    assert res.due_accuracy == 0.75  # Murat: model's invented due was nulled; gold has one
