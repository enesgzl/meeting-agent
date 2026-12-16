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
        "stage.started": "{stage} başladı",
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
        "md.unknown": "belirtilmedi",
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
        "ui.title": "Toplantı Asistanı",
        "ui.tagline": "Kaydedin, yazıya dökün, özetleyin. Her şey bu bilgisayarda kalır.",
        "ui.offline": "%100 yerel",
        "ui.brand_sub": "Yerel · Özel · Çevrimdışı",
        "ui.status": "Durum",
        "ui.n_models": "{n} model",
        "ui.ollama_hint": "Başlatmak için: ollama serve",
        "ui.ollama_ok": "Ollama bağlı",
        "ui.ollama_off": "Ollama kapalı",
        "ui.step1": "Katılımcıların onayını alın.",
        "ui.step2": "Kaydı başlatın; konuşmalar canlı olarak yazıya dökülür.",
        "ui.step3": "Durdurduğunuzda özet, kararlar ve görevler hazırlanır.",
        "ui.recording_badge": "KAYIT SÜRÜYOR",
        "ui.metric_duration": "Süre",
        "ui.metric_decisions": "Karar",
        "ui.metric_actions": "Görev",
        "ui.metric_lines": "Konuşma satırı",
        "ui.tab_overview": "Özet",
        "ui.tab_details": "Ayrıntılar",
        "ui.search": "Transkriptte ara",
        "ui.no_match": "Eşleşen satır yok.",
        "ui.not_analyzed": "Bu toplantı henüz analiz edilmedi.",
        "ui.analyze": "Analiz et",
        "ui.rejected_title": "Doğrulamada elenenler",
        "ui.rejected_help": (
            "Model bunları önerdi, ancak transkriptte dayanağı bulunamadığı için sonuçlara "
            "eklenmedi (ya da alan boşaltıldı)."
        ),
        "ui.kind": "Tür",
        "ui.reason": "Sebep",
        "ui.content": "İçerik",
        "ui.detail_model": "Dil modeli",
        "ui.detail_windows": "Analiz bölümü",
        "ui.detail_calls": "LLM çağrısı",
        "ui.detail_language": "Dil",
        "ui.superseded": "Sonradan değişti",
        "ui.file_hint": "WAV, MP3, M4A, FLAC, OGG, WEBM, MP4. Dosya bu bilgisayardan çıkmaz.",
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
        "ui.export": "Dışa aktar",
        "ui.settings": "Ayarlar",
        "ui.language": "Arayüz dili",
        "ui.whisper_model": "Whisper modeli",
        "ui.llm_model": "LLM modeli (Ollama)",
        "ui.privacy": (
            "Her şey bu bilgisayarda kalır. Veriler: {path}. Tek ağ bağlantısı yerel "
            "Ollama'ya (localhost)."
        ),
        "ui.tab_record": "Kayıt",
        "ui.tab_file": "Dosya yükle",
        "ui.tab_sessions": "Toplantılar",
        "ui.record_intro": (
            "Mikrofon ('Ben') ve bilgisayarın sesi ('Diğerleri') ayrı kanallar olarak "
            "kaydedilir; kayıt sürerken yazıya dökülür, durdurunca özet çıkarılır. "
            "Hoparlör yerine kulaklık kullanmak transkripti iyileştirir."
        ),
        "ui.consent": "Toplantıdaki herkes kayda onay verdi (KVKK: açık rıza).",
        "ui.start": "Kaydı başlat",
        "ui.stop": "Durdur ve özetle",
        "ui.elapsed": "Süre",
        "ui.segments": "Segment (mik / sistem)",
        "ui.transcribed": "Yazıya dökülen",
        "ui.queued": "Sırada",
        "ui.live_preview": "Canlı ön izleme (son satırlar, yankı filtresi uygulanmamış)",
        "ui.finishing": "Son segmentler yazıya dökülüyor...",
        "ui.upload": "Ses dosyası seç",
        "ui.process": "Yazıya dök ve özetle",
        "ui.no_sessions": "Henüz toplantı yok. Bir kayıt yapın ya da ses dosyası yükleyin.",
        "ui.pick_session": "Toplantı",
        "ui.reanalyze": "Yeniden analiz et",
        "ui.transcribe_session": "Oturumu yazıya dök",
        "ui.transcript": "Transkript",
        "ui.download_md": "Markdown",
        "ui.download_json": "JSON",
        "ui.download_txt": "Transkript (.txt)",
    },
    "en": {
        "speaker.me": "Me",
        "speaker.others": "Others",
        "recording.started": (
            "RECORDING STARTED. Microphone and system audio are being recorded. "
            "Make sure everyone in the meeting has consented to the recording."
        ),
        "recording.stopped": "Recording stopped.",
        "stage.started": "{stage} started",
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
        "md.unknown": "not stated",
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
        "ui.title": "Meeting Agent",
        "ui.tagline": "Record, transcribe and summarize. Everything stays on this computer.",
        "ui.offline": "100% local",
        "ui.brand_sub": "Local · Private · Offline",
        "ui.status": "Status",
        "ui.n_models": "{n} models",
        "ui.ollama_hint": "Start it with: ollama serve",
        "ui.ollama_ok": "Ollama connected",
        "ui.ollama_off": "Ollama is not running",
        "ui.step1": "Get everyone's consent.",
        "ui.step2": "Start recording; speech is transcribed live.",
        "ui.step3": "When you stop, the summary, decisions and action items are prepared.",
        "ui.recording_badge": "RECORDING",
        "ui.metric_duration": "Duration",
        "ui.metric_decisions": "Decisions",
        "ui.metric_actions": "Action items",
        "ui.metric_lines": "Transcript lines",
        "ui.tab_overview": "Overview",
        "ui.tab_details": "Details",
        "ui.search": "Search the transcript",
        "ui.no_match": "No matching lines.",
        "ui.not_analyzed": "This meeting has not been analyzed yet.",
        "ui.analyze": "Analyze",
        "ui.rejected_title": "Removed by grounding",
        "ui.rejected_help": (
            "The model suggested these, but no support was found in the transcript, so they "
            "were left out (or the field was cleared)."
        ),
        "ui.kind": "Kind",
        "ui.reason": "Reason",
        "ui.content": "Content",
        "ui.detail_model": "Language model",
        "ui.detail_windows": "Analysis parts",
        "ui.detail_calls": "LLM calls",
        "ui.detail_language": "Language",
        "ui.superseded": "Changed later",
        "ui.file_hint": "WAV, MP3, M4A, FLAC, OGG, WEBM, MP4. The file never leaves this computer.",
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
        "ui.export": "Export",
        "ui.settings": "Settings",
        "ui.language": "UI language",
        "ui.whisper_model": "Whisper model",
        "ui.llm_model": "LLM model (Ollama)",
        "ui.privacy": (
            "Everything stays on this computer. Data: {path}. The only network "
            "connection is to the local Ollama (localhost)."
        ),
        "ui.tab_record": "Record",
        "ui.tab_file": "Upload",
        "ui.tab_sessions": "Meetings",
        "ui.record_intro": (
            "Microphone ('Me') and computer audio ('Others') are recorded as separate "
            "channels, transcribed while recording, and summarized when you stop. "
            "Headphones instead of speakers improve the transcript."
        ),
        "ui.consent": "Everyone in the meeting has consented to the recording.",
        "ui.start": "Start recording",
        "ui.stop": "Stop and summarize",
        "ui.elapsed": "Elapsed",
        "ui.segments": "Segments (mic / system)",
        "ui.transcribed": "Transcribed",
        "ui.queued": "Queued",
        "ui.live_preview": "Live preview (latest lines, echo filter not applied yet)",
        "ui.finishing": "Transcribing the last segments...",
        "ui.upload": "Choose an audio file",
        "ui.process": "Transcribe and summarize",
        "ui.no_sessions": "No meetings yet. Record one or upload an audio file.",
        "ui.pick_session": "Meeting",
        "ui.reanalyze": "Re-analyze",
        "ui.transcribe_session": "Transcribe session",
        "ui.transcript": "Transcript",
        "ui.download_md": "Markdown",
        "ui.download_json": "JSON",
        "ui.download_txt": "Transcript (.txt)",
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
