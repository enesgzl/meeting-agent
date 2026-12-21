"""Minimal i18n layer for user-facing strings.

All UI/CLI strings go through :func:`t`. Turkish is the primary language; English is kept
complete so it can be switched on with ``ui_language = "en"``. LLM prompts live next to the
analysis code but are keyed by the same language codes.
"""

from __future__ import annotations

from typing import Final

DEFAULT_LANG: Final = "tr"
FALLBACK_LANG: Final = "en"

MESSAGES: dict[str, dict[str, str]] = {
    "tr": {
        "speaker.me": "Ben",
        "speaker.others": "Diğerleri",
        "recording.started": (
            "KAYIT BAŞLADI. Mikrofon ve sistem sesi kaydediliyor. "
            "Toplantıdaki herkesin kayda onay verdiğinden emin olun."
        ),
        "recording.stopped": "Kayıt durduruldu.",
        "stage.finished": "{stage} bitti ({seconds:.1f} sn)",
        "doctor.ok": "TAMAM",
        "doctor.missing": "EKSİK",
        "doctor.title": "Ortam kontrolü",
        "config.title": "Geçerli ayarlar",
        "transcribe.progress": "Yazıya dökülüyor",
        "transcribe.cached": "Önbellekten yüklendi (yeniden işlenmedi): {path}",
        "transcribe.saved": "Transkript kaydedildi: {path}",
        "timings.title": "Ölçülen süreler (sn)",
        "benchmark.title": "Whisper benchmark (ölçülen değerler)",
        "benchmark.running": "Model test ediliyor: {model}",
        "benchmark.ollama_loaded": (
            "Uyarı: Ollama'da yüklü model(ler) var ({models}); VRAM ölçümü bozulabilir. "
            "`ollama stop <model>` ile boşaltabilirsiniz."
        ),
        "benchmark.saved": "Sonuçlar kaydedildi: {path}",
        "file.missing": "Dosya bulunamadı: {path}",
        "md.title": "Toplantı Notları",
        "md.summary": "Özet",
        "md.decisions": "Kararlar",
        "md.actions": "Görevler",
        "md.task": "Görev",
        "md.owner": "Sorumlu",
        "md.due": "Termin",
        "md.time": "Zaman",
        "md.evidence": "Kanıt alıntıları",
        "md.superseded": "Sonradan değişti, bkz. karar {n}",
        "md.footer": (
            "Yerel olarak üretildi · model: {model} · {windows} bölüm · {calls} LLM çağrısı · "
            "{rejected} doğrulanamayan öğe/alan elendi"
        ),
        "analyze.number_warning": "transkriptte geçmeyen sayı: {n}",
        "analyze.windows": "Bölümler analiz ediliyor",
        "analyze.supersede": "Çelişen kararlar kontrol ediliyor...",
        "analyze.summary": "Özet yazılıyor:",
        "analyze.cached": "Analiz önbellekten yüklendi (LLM çağrılmadı).",
        "analyze.saved": "Kaydedildi: {path}",
        "analyze.ollama_down": "Ollama'ya ulaşılamıyor ({url}). `ollama serve` çalışıyor mu?",
        "analyze.bad_input": "Desteklenmeyen transkript dosyası: {path} (.json veya .txt)",
        "record.devices": "Ses cihazları (WASAPI)",
        "record.using": "Mikrofon: {mic}\nSistem sesi: {system}",
        "record.hint": "Durdurmak için Ctrl+C.",
        "record.status": "KAYIT {elapsed} · segment: mikrofon {mic}, sistem {system}",
        "record.saved": "Oturum kaydedildi: {path}",
        "record.silent_system": (
            "Not: sistem sesinden hiç ses gelmedi (toplantı sesi hoparlörden çalmadı mı?)."
        ),
        "record.recovered": "Oturum kurtarıldı: {path} ({duration:.1f} sn ses)",
        "record.no_device": "Ses cihazı hatası: {error}",
        "record.live": "yazıya dökülen: {done}, sırada: {pending}",
        "record.ready": "Durdurduktan {seconds:.1f} sn sonra transkript hazır.",
        "session.transcribed": "{fresh} segment şimdi yazıya döküldü; transkript: {path}",
        "eval.no_cases": "gold.json içeren vaka bulunamadı: {path}",
        "eval.case": "Vaka: {name}",
        "eval.no_input": "{name}: ne ses (case.json) ne transcript.txt var; atlandı.",
        "eval.title": "Değerlendirme (görevler: kesinlik/duyarlılık)",
        "md.seconds": "{s} sn",
        "md.minutes": "{m} dk {s} sn",
        "md.n_decisions": "{n} karar",
        "md.n_actions": "{n} görev",
        "md.none": "Yok.",
        "md.recording_title": "Kayıt {time}",
        "ui.port_busy": "{port} numaralı port kullanımda. Deneyin: meeting-agent ui --port 8502",
        "reject.kind.decision": "Karar",
        "reject.kind.action_item": "Görev",
        "reject.kind.owner": "Sorumlu",
        "reject.kind.due": "Termin",
        "reject.kind.decision_text": "Karar metni",
        "reject.evidence": "Transkriptte karşılığı bulunamadı",
        "reject.unrelated": "Metin, alıntıyla ilgisiz",
        "reject.negation": "Olumsuz anlam kaybolmuştu; alıntının kendisi kullanıldı",
        "reject.line_marker": "İsim yerine satır numarası yazılmış",
        "reject.owner_far": "Bu isim alıntının yakınında geçmiyor",
        "reject.due_far": "Bu tarih alıntının yakınında geçmiyor",
        "reject.group": "'Diğerleri' bir kişi değil",
        "reject.me": "'Ben' bu cümleyi söylemedi",
        "reject.copy": "Bir kararla aynı cümle",
        "analyze.title": "Başlık ve etiketler hazırlanıyor...",
    },
    "en": {
        "speaker.me": "Me",
        "speaker.others": "Others",
        "recording.started": (
            "RECORDING STARTED. Microphone and system audio are being recorded. "
            "Make sure everyone in the meeting has consented to the recording."
        ),
        "recording.stopped": "Recording stopped.",
        "stage.finished": "{stage} finished ({seconds:.1f} s)",
        "doctor.ok": "OK",
        "doctor.missing": "MISSING",
        "doctor.title": "Environment check",
        "config.title": "Effective settings",
        "transcribe.progress": "Transcribing",
        "transcribe.cached": "Loaded from cache (not reprocessed): {path}",
        "transcribe.saved": "Transcript saved: {path}",
        "timings.title": "Measured timings (s)",
        "benchmark.title": "Whisper benchmark (measured values)",
        "benchmark.running": "Testing model: {model}",
        "benchmark.ollama_loaded": (
            "Warning: Ollama has model(s) loaded ({models}); VRAM measurement may be skewed. "
            "Free them with `ollama stop <model>`."
        ),
        "benchmark.saved": "Results saved: {path}",
        "file.missing": "File not found: {path}",
        "md.title": "Meeting Notes",
        "md.summary": "Summary",
        "md.decisions": "Decisions",
        "md.actions": "Action items",
        "md.task": "Task",
        "md.owner": "Owner",
        "md.due": "Due",
        "md.time": "Time",
        "md.evidence": "Evidence quotes",
        "md.superseded": "Changed later, see decision {n}",
        "md.footer": (
            "Generated locally · model: {model} · {windows} parts · {calls} LLM calls · "
            "{rejected} ungrounded items/fields dropped"
        ),
        "analyze.number_warning": "number not in transcript: {n}",
        "analyze.windows": "Analyzing parts",
        "analyze.supersede": "Checking for contradicting decisions...",
        "analyze.summary": "Writing summary:",
        "analyze.cached": "Analysis loaded from cache (no LLM calls).",
        "analyze.saved": "Saved: {path}",
        "analyze.ollama_down": "Cannot reach Ollama ({url}). Is `ollama serve` running?",
        "analyze.bad_input": "Unsupported transcript file: {path} (.json or .txt)",
        "record.devices": "Audio devices (WASAPI)",
        "record.using": "Microphone: {mic}\nSystem audio: {system}",
        "record.hint": "Press Ctrl+C to stop.",
        "record.status": "REC {elapsed} · segments: mic {mic}, system {system}",
        "record.saved": "Session saved: {path}",
        "record.silent_system": (
            "Note: no system audio was captured (was the meeting audio playing on speakers?)."
        ),
        "record.recovered": "Session recovered: {path} ({duration:.1f} s of audio)",
        "record.no_device": "Audio device error: {error}",
        "record.live": "transcribed: {done}, queued: {pending}",
        "record.ready": "Transcript ready {seconds:.1f} s after stopping.",
        "session.transcribed": "{fresh} segment(s) transcribed now; transcript: {path}",
        "eval.no_cases": "No case with gold.json found under: {path}",
        "eval.case": "Case: {name}",
        "eval.no_input": "{name}: neither audio (case.json) nor transcript.txt; skipped.",
        "eval.title": "Evaluation (action items: precision/recall)",
        "md.seconds": "{s} s",
        "md.minutes": "{m} min {s} s",
        "md.n_decisions": "{n} decisions",
        "md.n_actions": "{n} action items",
        "md.none": "None.",
        "md.recording_title": "Recording {time}",
        "ui.port_busy": "Port {port} is in use. Try another one: meeting-agent ui --port 8502",
        "reject.kind.decision": "Decision",
        "reject.kind.action_item": "Action item",
        "reject.kind.owner": "Owner",
        "reject.kind.due": "Due date",
        "reject.kind.decision_text": "Decision text",
        "reject.evidence": "No support found in the transcript",
        "reject.unrelated": "Text unrelated to its quote",
        "reject.negation": "Negation was lost; the quote itself is used",
        "reject.line_marker": "A line number instead of a name",
        "reject.owner_far": "This name is not mentioned near the quote",
        "reject.due_far": "This date is not mentioned near the quote",
        "reject.group": "'Others' is not a person",
        "reject.me": "'Me' did not say this line",
        "reject.copy": "Same sentence as a decision",
        "analyze.title": "Preparing title and tags...",
    },
}

_current_lang: str = DEFAULT_LANG


def set_language(lang: str) -> None:
    global _current_lang
    if lang not in MESSAGES:
        raise ValueError(f"Unsupported language {lang!r}; available: {sorted(MESSAGES)}")
    _current_lang = lang


def get_language() -> str:
    return _current_lang


def t(key: str, lang: str | None = None, **kwargs: object) -> str:
    """Translate ``key``; falls back to English, then to the key itself."""
    lang = lang or _current_lang
    template = MESSAGES.get(lang, {}).get(key) or MESSAGES[FALLBACK_LANG].get(key) or key
    return template.format(**kwargs) if kwargs else template
