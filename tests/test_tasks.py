"""Task store, deadlines, calendar export, templates, chat context, long files."""

from __future__ import annotations

import wave
from datetime import date

import numpy as np
import pytest

from conftest import FakeSeg
from fake_llm import ScriptedLLM
from meeting_agent.analyze.chat import build_messages, select_lines
from meeting_agent.analyze.llm import LLMError
from meeting_agent.analyze.reduce import assign_sections, write_title
from meeting_agent.config import WhisperSettings
from meeting_agent.dates import resolve_due
from meeting_agent.export import to_markdown
from meeting_agent.ics import to_ics
from meeting_agent.pipeline import transcribe_long, transcript_cache_key
from meeting_agent.schemas import ActionItem, MeetingAnalysis, Segment, Transcript
from meeting_agent.store import Store, clean_tags
from meeting_agent.templates import TEMPLATES, apply_template
from meeting_agent.transcribe import WhisperTranscriber
from meeting_agent.transcribe.whisper import iter_audio_blocks

REF = date(2026, 12, 16)  # a Wednesday


@pytest.mark.parametrize(
    "text,expected",
    [
        ("cuma", date(2026, 12, 18)),
        ("cumaya kadar", date(2026, 12, 18)),
        ("Pazartesi öğlene kadar", date(2026, 12, 21)),
        ("cumartesi", date(2026, 12, 19)),
        ("pazar günü", date(2026, 12, 20)),
        ("Çarşamba", date(2026, 12, 23)),  # said on a Wednesday: the next one
        ("haftaya salı", date(2026, 12, 22)),
        ("yarın sabah", date(2026, 12, 17)),
        ("bugün", REF),
        ("28 Aralığa kadar", date(2026, 12, 28)),
        ("3 Ocak", date(2027, 1, 3)),
        ("5 Mayıs 2027", date(2027, 5, 5)),
        ("10 Aralık", date(2026, 12, 10)),  # just passed: not moved to next year
        ("hafta sonu", date(2026, 12, 19)),
        ("ay sonu", date(2026, 12, 31)),
        ("3 gün içinde", date(2026, 12, 19)),
        ("2026-12-24", date(2026, 12, 24)),
        ("24.12.2026", date(2026, 12, 24)),
        ("by Friday", date(2026, 12, 18)),
        ("In 2 weeks", date(2026, 12, 30)),
        ("December 28th", date(2026, 12, 28)),
        ("ocağın ilk haftası", None),
        ("gelecek ay", None),
        ("en kısa zamanda", None),
        ("31 Şubat", None),
        (None, None),
    ],
)
def test_resolve_due(text, expected):
    assert resolve_due(text, REF) == expected


def analysis(*items: ActionItem, **kw) -> MeetingAnalysis:
    return MeetingAnalysis(action_items=list(items), **kw)


REPORT = ActionItem(task="Raporu hazırla", owner="Ayşe", due="cuma", evidence_quote="Ayşe raporu")
SLIDES = ActionItem(task="Sunumu yap", owner="Ben", evidence_quote="Sunumu ben yaparım")


@pytest.fixture
def store(settings) -> Store:
    return Store.open(settings)


def test_sync_resolves_dates_and_defaults_to_open(store):
    store.sync_analysis("m1", analysis(REPORT, SLIDES, title="Rapor", tags=["rapor"]), "v1", REF)
    report, slides = store.tasks("m1")
    assert (report.person, report.due_date, report.status) == ("Ayşe", date(2026, 12, 18), "open")
    assert slides.due_date is None
    assert store.meeting("m1").title == "Rapor"
    assert store.stamps() == {"m1": "v1"}


def test_reanalysis_keeps_user_edits(store):
    extra = ActionItem(task="Eski görev", evidence_quote="eskiden")
    store.sync_analysis("m1", analysis(REPORT, SLIDES, extra), "v1", REF)
    by_task = {x.task: x for x in store.tasks()}
    store.update_task(by_task["Raporu hazırla"].id, status="done")
    store.delete_task(by_task["Sunumu yap"].id)
    manual = store.add_task("Elle eklenen", "Ali", date(2026, 12, 30), "m1")

    # same sentences, reworded by the model; "Eski görev" is gone
    reworded = REPORT.model_copy(update={"task": "Rapor yazılsın"})
    store.sync_analysis("m1", analysis(reworded, SLIDES), "v2", REF)
    after = {x.task: x for x in store.tasks()}
    assert set(after) == {"Raporu hazırla", "Elle eklenen"}
    assert after["Raporu hazırla"].status == "done"
    assert after["Elle eklenen"].id == manual


def test_two_tasks_from_one_sentence_are_both_kept(store):
    both = SLIDES.model_copy(update={"task": "Salonu ayarla"})
    store.sync_analysis("m1", analysis(SLIDES, both), "v1", REF)
    assert {x.task for x in store.tasks()} == {"Sunumu yap", "Salonu ayarla"}


def test_meeting_date_moves_untouched_deadlines(store):
    store.sync_analysis("m1", analysis(REPORT), "v1", REF)
    store.set_meeting("m1", meeting_date=date(2026, 12, 1))
    assert store.tasks()[0].due_date == date(2026, 12, 4)
    store.sync_analysis("m1", analysis(REPORT), "v2", REF)  # the user's date still wins
    assert store.tasks()[0].due_date == date(2026, 12, 4)


def test_user_title_and_tags_win(store):
    store.set_meeting("m1", user_title="Benim başlığım", user_tags="#Bütçe, kvkk bütçe")
    store.sync_analysis("m1", analysis(title="LLM", tags=["llm"]), "v1", REF)
    info = store.meeting("m1")
    assert (info.title, info.tags) == ("Benim başlığım", ["bütçe", "kvkk"])
    store.delete_meeting("m1")
    assert store.meetings() == {} and store.tasks() == []


def test_update_task_validates(store):
    tid = store.add_task("İş")
    with pytest.raises(ValueError):
        store.update_task(tid, status="bitti")
    with pytest.raises(ValueError):
        store.update_task(tid, session="x")
    store.update_task(tid, task="  ")  # clearing the cell is ignored
    assert store.tasks()[0].task == "İş"
    with pytest.raises(ValueError):
        store.add_task("   ")


def test_clean_tags():
    assert clean_tags("#Bütçe, KVKK  bütçe") == ["bütçe", "kvkk"]
    assert clean_tags(["müşteri görüşmesi", "#"]) == ["müşteri-görüşmesi"]


def test_ics_has_open_dated_tasks_only(store):
    long = "Çok uzun; virgüllü, görev metni " * 5
    store.sync_analysis("m1", analysis(REPORT, SLIDES), "v1", REF)
    store.add_task(long, None, date(2026, 12, 31))
    done = store.add_task("Biten", None, date(2026, 12, 20))
    store.update_task(done, status="done")
    ics = to_ics(store.tasks(), {"m1": "Haftalık"})
    assert ics.count("BEGIN:VEVENT") == ics.count("END:VEVENT") == 2
    assert "DTSTART;VALUE=DATE:20261218\r\nDTEND;VALUE=DATE:20261219\r\n" in ics
    assert "SUMMARY:Raporu hazırla (Ayşe)" in ics
    assert all(len(line.encode()) <= 75 for line in ics.split("\r\n"))
    assert "uzun\\; virgüllü\\, görev" in ics.replace("\r\n ", "")
    # importing twice updates the same events
    uids = [x for x in ics.split("\r\n") if x.startswith("UID")]
    store.sync_analysis("m1", analysis(REPORT, SLIDES), "v2", REF)
    assert uids == [x for x in to_ics(store.tasks()).split("\r\n") if x.startswith("UID")]


def test_markdown_shows_day_status_and_tags():
    a = ActionItem(
        task="Rapor", due="cuma", due_date="2026-12-18", status="done", evidence_quote="q"
    )
    md = to_markdown(analysis(a, tags=["bütçe"]))
    assert "| ~~Rapor~~ ✅ | — | cuma (18 Aralık) |" in md
    assert "#bütçe" in md


# --- templates -------------------------------------------------------------------------


def test_template_changes_prompt_vocabulary_and_cache(settings):
    plain = transcript_cache_key(settings, ["x"], "int8")
    s = apply_template(settings, "legal", "Yılmaz Holding")
    assert s.whisper.hotwords.startswith("Yılmaz Holding, KVKK")
    assert s.analysis.template == "legal"
    assert settings.whisper.hotwords is None  # the original is untouched
    assert transcript_cache_key(s, ["x"], "int8") != plain
    assert apply_template(settings, "general").whisper.hotwords is None
    assert apply_template(settings, "yok").analysis.template == "general"


@pytest.mark.parametrize("key", [k for k in TEMPLATES if k != "general"])
def test_templates_cover_both_languages(key):
    tpl = TEMPLATES[key]
    for table in (tpl.sections, tpl.vocabulary):
        assert set(table) == {"tr", "en"}
    assert set(tpl.sections["tr"]) == set(tpl.sections["en"])


def test_sections_only_hold_existing_notes():
    notes = ["Not bir", "Not iki", "Not üç", "Not bir"]
    result = assign_sections(notes, {"a": "A", "b": "B"}, ScriptedLLM(), "tr")
    assert [(s.title, s.items) for s in result] == [
        ("A", ["Not bir", "Not üç"]),
        ("B", ["Not iki"]),
    ]


def test_title_failure_is_not_fatal():
    class Down(ScriptedLLM):
        def chat(self, *a, **kw):
            raise LLMError("down")

    assert write_title("Özet", [], "", Down(), "tr") == (None, [])
    assert assign_sections(["x"], {"a": "A"}, Down(), "tr") == []


def test_title_must_be_spoken():
    llm = ScriptedLLM()
    spoken = "Yayın tarihini erteledik, bütçeyi konuştuk. Toplantı bitti."

    def title(text: str, *tags: str):
        llm.title = {"title": text, "tags": list(tags)}
        return write_title("Özet", [], spoken, llm, "tr")

    assert title("Yayın tarihi ve bütçe", "yayın") == ("Yayın tarihi ve bütçe", ["yayın"])
    # generic, garbled, or about something nobody said: built from the checked tags
    assert title("Toplantı Özeti", "bütçe", "yayın") == ("Bütçe, yayın", ["bütçe", "yayın"])
    assert title("Yayın tarihi ve erteşine karar", "yayın")[0] == "Yayın tarihi"
    assert title("Yayın erteşine", "hukuki", "yayın") == ("Yayın", ["yayın"])
    assert title("Toplantı Özeti", "uzay") == (None, [])


# --- chat -------------------------------------------------------------------------------


def test_chat_context_selects_relevant_lines(settings):
    segs = [Segment(start=i * 5, end=i * 5 + 5, text=f"Dolgu cümlesi {i}") for i in range(2000)]
    segs[1500].text = "Bütçeyi yüz bin lira olarak belirledik"
    lines = select_lines(segs, "Bütçe ne kadar?", 2000)
    assert any("yüz bin lira" in x for x in lines)
    assert sum(map(len, lines)) <= 2000
    broad = select_lines(segs, "Özetle", 2000)
    assert broad[0].startswith("[00:00]") and "02:" in broad[-1]  # spread over the meeting
    msgs = build_messages("Bütçe ne kadar?", [], Transcript(segments=segs), None, settings)
    assert len(msgs[0]["content"]) < 2 * settings.llm.num_ctx
    assert msgs[-1] == {"role": "user", "content": "Bütçe ne kadar?"}


# --- long files -------------------------------------------------------------------------


def _speech_with_gaps(path, seconds: int, sr: int = 16000):
    t = np.arange(seconds * sr) / sr
    pcm = 0.3 * np.sin(2 * np.pi * 300 * t)
    pcm[(t % 7) > 6] = 0  # one silent second in every seven
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((pcm * 32767).astype("<i2").tobytes())
    return path


def test_blocks_cover_the_file_and_cut_in_silence(tmp_path):
    pytest.importorskip("av")
    path = _speech_with_gaps(tmp_path / "long.wav", 100)
    blocks = list(iter_audio_blocks(path, 30))
    assert sum(map(len, blocks)) == 100 * 16000
    assert all(len(b) <= 30 * 16000 for b in blocks)
    pos = 0
    for b in blocks[:-1]:
        pos += len(b) / 16000
        assert pos % 7 > 6  # inside a pause


def test_long_file_is_transcribed_in_blocks(tmp_path, fake_factory, monkeypatch):
    pytest.importorskip("av")
    monkeypatch.setattr("meeting_agent.pipeline.LONG_FILE_SECONDS", 40)
    monkeypatch.setattr("meeting_agent.pipeline.BLOCK_SECONDS", 30)
    path = _speech_with_gaps(tmp_path / "long.wav", 70)
    tr = WhisperTranscriber(
        WhisperSettings(device="cpu", hotwords="KVKK"),
        lambda size, **kw: _with_one_segment(fake_factory(size, **kw)),
    )
    seen: list[float] = []
    out = transcribe_long(tr, path, progress=lambda done, total: seen.append(done / total))
    calls = fake_factory.created[0].calls
    assert len(calls) == 3 and all("Konular: KVKK." in c["hotwords"] for c in calls)
    assert out.duration == pytest.approx(70)
    starts = [s.start for s in out.segments]
    assert starts == sorted(starts) and starts[0] == 1 and starts[-1] > 40
    assert seen == sorted(seen) and seen[-1] == 1


def _with_one_segment(model):
    model.segments = [FakeSeg(1.0, 2.0, "Merhaba")]
    return model
