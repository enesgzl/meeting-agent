from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from fake_llm import ScriptedLLM
from meeting_agent.analyze import AnalysisEvents, analyze_transcript
from meeting_agent.analyze.chunking import make_windows, max_window_chars
from meeting_agent.analyze.evidence import match_evidence, mentioned_in, parse_ts
from meeting_agent.analyze.llm import LLMBudgetExceeded, OllamaClient
from meeting_agent.analyze.reduce import dedupe_actions, dedupe_decisions
from meeting_agent.config import LLMSettings
from meeting_agent.export import to_markdown
from meeting_agent.schemas import ActionItem, Decision, Segment, Transcript

FIXTURE = Path(__file__).parent / "fixtures" / "meeting_tr_sprint.txt"


@pytest.fixture
def transcript() -> Transcript:
    return Transcript.from_text(FIXTURE.read_text(encoding="utf-8"), language="tr")


# --- parsing & chunking ------------------------------------------------------------


def test_from_text_parses_speakers_and_times(transcript):
    first, last = transcript.segments[0], transcript.segments[-1]
    assert (first.start, first.speaker) == (5, "Ben")
    assert transcript.segments[1].speaker == "Diğerleri"
    assert first.end == transcript.segments[1].start
    assert last.start == 16 * 60 + 20
    assert transcript.duration == last.end


def test_windows_cover_everything_with_overlap(transcript):
    windows = make_windows(transcript, window_minutes=6, overlap_seconds=30)
    assert len(windows) == 3
    covered = {id(s) for w in windows for s in w.segments}
    assert covered == {id(s) for s in transcript.segments}
    # overlap: a segment around 11:05 is in windows 2 and 3
    murat = next(s for s in transcript.segments if "Murat" in s.text)
    assert sum(murat in w.segments for w in windows) == 2


def test_windows_split_when_too_long(transcript):
    windows = make_windows(transcript, window_minutes=30, overlap_seconds=0, max_chars=800)
    assert len(windows) > 1
    assert all(len(w.text) <= 800 or len(w.segments) == 1 for w in windows)
    assert [w.index for w in windows] == list(range(len(windows)))


def test_max_window_chars_respects_context():
    assert max_window_chars(8192, 1024) > max_window_chars(4096, 1024)
    assert max_window_chars(2048, 2048) == 1000  # floor


# --- evidence ------------------------------------------------------------------------


def test_evidence_match_and_reject():
    segs = [
        Segment(start=0, end=5, text="Tamam, zaman aşımını on beş saniyeye çıkarıyoruz."),
        Segment(start=5, end=9, text="Bu değişikliği Burak yapsın."),
    ]
    m = match_evidence("Zaman aşımını on beş saniyeye çıkarıyoruz", segs)
    assert m.score >= 95 and m.segment is segs[0]
    assert match_evidence("bütçeyi yüzde on artırıyoruz", segs).score < 80
    # quote spanning a segment boundary
    span = match_evidence("çıkarıyoruz bu değişikliği burak yapsın", segs)
    assert span.score >= 90


def test_long_invented_quote_containing_real_text_is_rejected():
    segs = [Segment(start=0, end=2, text="Olur.")]
    assert match_evidence("Olur, Ahmet raporu yarın sabaha kadar teslim edecek", segs).score < 80


def test_mentioned_in_and_parse_ts():
    assert mentioned_in("cuma", "Elif bitirecek, cumaya kadar", 80)
    assert not mentioned_in("15 Ocak", "gelecek toplantıda anlatsın", 80)
    assert mentioned_in("İSTANBUL", "istanbul ofisi", 80)
    assert parse_ts("00:13:20") == 800
    assert parse_ts("[01:02]") == 62
    assert parse_ts("yarın") is None


def test_clean_quote_strips_copied_markers():
    from meeting_agent.text import clean_quote

    assert clean_quote("[00:01:40] Ben: Zaman aşımını çıkarıyoruz.") == "Zaman aşımını çıkarıyoruz."
    assert clean_quote("L12 Diğerleri: Ayşe hazırlasın") == "Ayşe hazırlasın"
    assert clean_quote('"Sunumu da ben yaparım"') == "Sunumu da ben yaparım"
    assert clean_quote("Saat 14:30'da başlayalım") == "Saat 14:30'da başlayalım"


def test_numbers_in_turkish_words_and_digits():
    from meeting_agent.text import numbers_in

    assert 15 in numbers_in("zaman aşımını on beş saniyeye çıkarıyoruz")
    assert {24} <= numbers_in("yirmi dört Ocak Cuma")
    assert 210 in numbers_in("iki yüz on talep geldi")
    assert 20 in numbers_in("maliyetler %20 arttı")
    assert 20 in numbers_in("yüzde yirmi arttı")
    assert numbers_in("onu bin kere söyledim") == set()  # "onu"/"bin" are not numbers here


def _window(lines: list[tuple[str, str]]):
    from meeting_agent.analyze.chunking import Window

    segs = [
        Segment(start=i * 10.0, end=i * 10.0 + 9, text=text, speaker=spk)
        for i, (spk, text) in enumerate(lines)
    ]
    return Window(0, 0.0, len(lines) * 10.0, segs)


def test_grounding_owner_rules_numbers_and_timestamps():
    from meeting_agent.analyze.extract import ground_window
    from meeting_agent.schemas import LLMWindowOutput

    w = _window(
        [
            ("Ben", "Herkese merhaba."),
            ("Diğerleri", "Zaman aşımını on beş saniyeye çıkaralım."),
            ("Diğerleri", "Murat e-posta gecikmesini analiz etsin."),
            ("Ben", "Mağaza açıklamalarını da ben güncellerim."),
            ("Diğerleri", "Bir de Elif raporu cumaya kadar bitirsin."),
        ]
    )
    raw = LLMWindowOutput.model_validate(
        {
            "decisions": [
                {
                    "line": 2,
                    "evidence_quote": "[00:00:10] Diğerleri: Zaman aşımını on beş "
                    "saniyeye çıkaralım",
                    "text": "Zaman aşımı 30 saniyeye çıkarılacak",
                },
            ],
            "action_items": [
                {
                    "line": 3,
                    "evidence_quote": "Murat e-posta gecikmesini analiz etsin",
                    "task": "Gecikmeyi analiz et",
                    "owner": "Ben",
                    "due": "yarın",
                },
                {
                    "line": 4,
                    "evidence_quote": "Mağaza açıklamalarını da ben güncellerim",
                    "task": "Açıklamaları güncelle",
                    "owner": "Ben",
                },
                {
                    "line": 2,
                    "evidence_quote": "Zaman aşımını on beş saniyeye çıkaralım",
                    "task": "Zaman aşımını 15 saniyeye çıkar",
                    "owner": "Diğerleri",
                },
                {
                    "line": 5,
                    "evidence_quote": "Elif raporu cumaya kadar bitirsin",
                    "task": "Raporu bitir",
                    "owner": "Murat",
                    "due": "cuma",
                },
            ],
        }
    )
    res = ground_window(w, raw, min_score=80, lang="tr")
    (dec,) = res.decisions
    assert dec.timestamp == 10.0  # from the matched line, not from the model
    assert dec.evidence_quote.startswith("Zaman aşımını")  # copied prefix removed
    assert dec.warnings == ["transkriptte geçmeyen sayı: 30"]
    a_murat, a_me, a_group, a_elif = res.action_items
    assert a_murat.owner is None  # "Ben" did not say that line
    assert a_murat.due is None  # "yarın" never said
    assert a_me.owner == "Ben"
    assert a_group.owner is None and a_group.warnings == []  # 15 == "on beş"
    assert a_elif.owner is None  # Murat is in the window, but not near this evidence
    assert a_elif.due == "cuma"
    reasons = sorted(r.reason for r in res.rejected)
    assert "'me' did not say the evidence line" in reasons
    assert "group label is not an owner" in reasons
    assert "owner not near the evidence" in reasons


def test_grounding_rejects_text_unrelated_to_quote():
    """Measured qwen2.5:3b failure: real quote paired with an unrelated sentence."""
    from meeting_agent.analyze.extract import ground_window
    from meeting_agent.schemas import LLMWindowOutput

    w = _window(
        [
            ("Diğerleri", "Herkese günaydın, toplantıya hoş geldiniz."),
            ("Diğerleri", "Test ekibi 2 kritik hata buldu."),
            ("Diğerleri", "Ayşe bu iki hatayı çarşamba gününe kadar kapatacak."),
        ]
    )
    raw = LLMWindowOutput.model_validate(
        {
            "decisions": [
                {"evidence_quote": "Test ekibi 2 kritik hata buldu",
                 "text": "Günaydın ve toplantı konuları belirlendi"},
            ],
            "action_items": [
                {"evidence_quote": "Ayşe bu iki hatayı çarşamba gününe kadar kapatacak",
                 "task": "Hataları kapat", "owner": "Ayşe", "due": "çarşamba"},
            ],
        }
    )  # fmt: skip
    res = ground_window(w, raw, min_score=80, lang="tr")
    assert res.decisions == []
    assert [r.reason for r in res.rejected] == ["text unrelated to its evidence"]
    assert [a.task for a in res.action_items] == ["Hataları kapat"]  # "hata" stem shared


def test_prompt_uses_numbered_lines(transcript, settings, tmp_path):
    llm = ScriptedLLM()
    analyze_transcript(transcript, settings, llm, tmp_path / "o")
    user = llm.requests[0]["messages"][1]["content"]
    assert "L1 Ben: Herkese merhaba" in user
    assert "[00:00:05]" not in user


# --- full map-reduce with scripted LLM --------------------------------------------


def run(transcript, settings, tmp_path, llm=None, **kw):
    llm = llm or ScriptedLLM()
    analysis, cached = analyze_transcript(transcript, settings, llm, tmp_path / "out", **kw)
    return analysis, cached, llm


def test_analysis_end_to_end(transcript, settings, tmp_path):
    analysis, cached, llm = run(transcript, settings, tmp_path)
    assert not cached
    assert analysis.windows == 3

    texts = [d.text for d in analysis.decisions]
    assert "Bütçe yüzde on artırılacak" not in texts  # hallucination rejected
    assert len(texts) == 4
    tuesday = next(d for d in analysis.decisions if "salı" in d.text)
    wednesday = next(d for d in analysis.decisions if "çarşamba" in d.text)
    assert analysis.decisions[tuesday.superseded_by] is wednesday
    assert wednesday.superseded_by is None

    by_task = {a.task: a for a in analysis.action_items}
    timeout = by_task["Ödeme servisinde zaman aşımını 15 saniyeye çıkar"]
    assert (timeout.owner, timeout.due) == ("Selin", "cuma")  # latest statement wins
    assert any("Burak → Selin" in c for c in timeout.changes)  # ...and is flagged
    assert any("perşembe → cuma" in c for c in timeout.changes)

    assert by_task["Hata mesajı metinlerini sadeleştir"].owner is None  # invented owner
    murat = [a for a in analysis.action_items if a.owner == "Murat"]
    assert len(murat) == 1  # overlap duplicate merged
    assert murat[0].due is None  # invented due date dropped
    assert by_task["Mağaza açıklamalarını güncelle"].owner == "Ben"
    assert by_task["Kalan iki ekranın testlerini bitir"].due == "cuma"

    # timestamps come from the matched transcript segment
    assert by_task["Mağaza açıklamalarını güncelle"].timestamp == 7 * 60 + 40
    assert analysis.rejected_count >= 3 + 1 + 1  # 3 hallucinations, 1 owner, >=1 due
    assert analysis.summary.startswith("Ekip")
    labels = [r["label"] for r in llm.requests]
    assert labels == ["window-0", "window-1", "window-2", "supersede", "summary", "title"]
    assert analysis.llm_calls == 6
    assert analysis.title == "Ödeme ve mobil yayın planı"
    assert analysis.tags == ["ödeme", "mobil"]  # "uzay" is not in the notes


def test_window_requests_use_schema_and_turkish_prompt(transcript, settings, tmp_path):
    _, _, llm = run(transcript, settings, tmp_path)
    req = llm.requests[0]
    assert req["schema"]["properties"].keys() >= {"summary", "decisions", "action_items"}
    assert "null" in req["messages"][0]["content"]
    assert "KELİMESİ KELİMESİNE" in req["messages"][0]["content"]


def test_cache_prevents_repeat_work(transcript, settings, tmp_path):
    run(transcript, settings, tmp_path)
    analysis, cached, llm2 = run(transcript, settings, tmp_path)
    assert cached and llm2.calls == []
    assert analysis.windows == 3

    # Final result removed: windows still cached, only reduce calls happen.
    (tmp_path / "out" / "analysis.json").unlink()
    _, cached, llm3 = run(transcript, settings, tmp_path)
    assert not cached
    assert [r["label"] for r in llm3.requests] == ["supersede", "summary", "title"]


def test_cache_invalidated_by_model_change(transcript, settings, tmp_path):
    run(transcript, settings, tmp_path)
    settings.llm.model = "qwen2.5:7b"
    _, cached, llm = run(transcript, settings, tmp_path)
    assert not cached
    assert len(llm.requests) == 6


def test_invalid_json_retried_once(transcript, settings, tmp_path):
    analysis, _, llm = run(transcript, settings, tmp_path, llm=ScriptedLLM(bad_json_first=1))
    labels = [r["label"] for r in llm.requests]
    assert labels[:2] == ["window-0", "window-0-retry"]
    assert len(analysis.decisions) == 4


def test_invalid_json_twice_marks_error_and_is_not_cached(transcript, settings, tmp_path):
    analysis, _, _ = run(transcript, settings, tmp_path, llm=ScriptedLLM(bad_json_first=2))
    assert not (tmp_path / "out" / "windows" / "000.json").exists()
    assert not (tmp_path / "out" / "analysis.json").exists()
    assert (tmp_path / "out" / "windows" / "001.json").exists()
    assert analysis.windows == 3


def test_invalid_supersede_pairs_ignored(transcript, settings, tmp_path):
    llm = ScriptedLLM(
        supersede=lambda _: [
            {"old_id": 3, "new_id": 1, "reason": "x"},
            {"old_id": 0, "new_id": 99, "reason": "x"},
        ]
    )
    analysis, _, _ = run(transcript, settings, tmp_path, llm=llm)
    assert all(d.superseded_by is None for d in analysis.decisions)


def test_summary_is_streamed(transcript, settings, tmp_path):
    pieces: list[str] = []
    stages: list[str] = []
    done: list[tuple[int, bool]] = []
    events = AnalysisEvents(
        on_summary_token=pieces.append,
        on_stage=stages.append,
        on_window_done=lambda wa, cached: done.append((wa.index, cached)),
    )
    analysis, _, _ = run(transcript, settings, tmp_path, events=events)
    assert len(pieces) > 1
    assert "".join(pieces).strip() == analysis.summary
    assert stages == ["supersede", "summary", "title"]
    assert done == [(0, False), (1, False), (2, False)]


def test_empty_transcript(settings, tmp_path):
    analysis, _, llm = run(Transcript(), settings, tmp_path)
    assert analysis.windows == 0 and analysis.summary == ""
    assert llm.requests == []


# --- reduce helpers -------------------------------------------------------------------


def test_unrelated_supersede_pairs_ignored(transcript, settings, tmp_path):
    # model claims "timeout" was superseded by "e-mail provider": no shared topic -> ignored
    def bogus(listing: str) -> list[dict]:
        ids = {}
        for line in listing.splitlines():
            n = int(line.split(".")[0])
            if "zaman aşımı" in line.lower():
                ids["old"] = n
            if "sağlayıcı" in line.lower():
                ids["new"] = n
        return [{"old_id": ids["old"], "new_id": ids["new"], "reason": "x"}]

    analysis, _, _ = run(transcript, settings, tmp_path, llm=ScriptedLLM(supersede=bogus))
    assert all(d.superseded_by is None for d in analysis.decisions)


def test_share_topic():
    from meeting_agent.analyze.reduce import share_topic

    assert share_topic("Mobil yayın salı günü yapılacak", "Yayını çarşambaya aldık")
    assert not share_topic("Hata mesajları için not alalım", "Testler yüzde doksan tamam")


def test_consecutive_distinct_decisions_are_not_merged():
    a = Decision(
        text="Yayın salı yapılacak", evidence_quote="yayını salı gününe alalım", timestamp=10
    )
    b = Decision(
        text="Elif testleri bitirecek", evidence_quote="testini Elif bitirecek", timestamp=15
    )
    assert len(dedupe_decisions([a, b])) == 2


def test_same_moment_disagreement_is_not_flagged_as_change():
    a = ActionItem(
        task="Raporu hazırla", owner="Ayşe", evidence_quote="Ayşe raporu hazırlasın", timestamp=100
    )
    b = ActionItem(
        task="Raporu hazırla", owner="Ben", evidence_quote="Ayşe raporu hazırlasın", timestamp=100
    )
    merged = dedupe_actions([a, b])
    assert len(merged) == 1
    assert merged[0].owner == "Ayşe" and merged[0].changes == []


def test_null_owner_filled_without_flag():
    a = ActionItem(task="Raporu hazırla", evidence_quote="raporu hazırlamak lazım", timestamp=100)
    b = ActionItem(
        task="Raporu hazırla", owner="Ayşe", evidence_quote="raporu Ayşe hazırlasın", timestamp=400
    )
    merged = dedupe_actions([a, b])
    assert merged[0].owner == "Ayşe" and merged[0].changes == []


# --- export ---------------------------------------------------------------------------


def test_markdown_export(transcript, settings, tmp_path):
    analysis, _, _ = run(transcript, settings, tmp_path)
    md = to_markdown(analysis)
    assert md.startswith("# Toplantı Notları")
    assert "## Kararlar" in md and "## Görevler" in md
    assert "~~Mobil yayın salı günü yapılacak~~" in md
    assert "| — |" in md  # null owner/due rendered explicitly
    assert "Burak → Selin" in md


# --- Ollama client (HTTP mocked) ------------------------------------------------------


def _ndjson(*chunks: dict) -> bytes:
    return b"\n".join(json.dumps(c).encode() for c in chunks)


def test_ollama_client_request_and_stream():
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        body = _ndjson(
            {"message": {"content": '{"a":'}, "done": False},
            {"message": {"content": " 1}"}, "done": False},
            {
                "message": {"content": ""},
                "done": True,
                "prompt_eval_count": 120,
                "eval_count": 7,
                "eval_duration": 500_000_000,
                "load_duration": 1_000_000_000,
            },
        )
        return httpx.Response(200, content=body)

    s = LLMSettings(num_ctx=4096, keep_alive="10m", temperature=0.0)
    client = OllamaClient(s, transport=httpx.MockTransport(handler))
    tokens: list[str] = []
    resp = client.chat(
        [{"role": "user", "content": "x"}], schema={"type": "object"}, on_token=tokens.append
    )
    assert resp.text == '{"a": 1}'
    assert tokens == ['{"a":', " 1}"]
    assert seen["keep_alive"] == "10m"
    assert seen["options"] == {
        "num_ctx": 4096,
        "num_predict": 1024,
        "temperature": 0.0,
        "seed": 42,
    }
    assert seen["format"] == {"type": "object"} and seen["stream"] is True
    assert resp.stats.prompt_tokens == 120 and resp.stats.eval_seconds == 0.5
    assert resp.stats.load_seconds == 1.0 and not resp.stats.context_full


def test_ollama_client_flags_context_overflow_and_budget():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=_ndjson({"done": True, "prompt_eval_count": 2048}))

    s = LLMSettings(num_ctx=2048, max_calls_per_run=1)
    client = OllamaClient(s, transport=httpx.MockTransport(handler))
    resp = client.chat([{"role": "user", "content": "x"}])
    assert resp.stats.context_full
    with pytest.raises(LLMBudgetExceeded):
        client.chat([{"role": "user", "content": "x"}])
