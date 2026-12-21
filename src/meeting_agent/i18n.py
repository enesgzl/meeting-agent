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
        "ui.brand_sub": "Yerel · Özel · Çevrimdışı",
        "ui.status": "Durum",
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
        "ui.whisper_model": "Whisper modeli",
        "ui.whisper_help": "Büyük model daha az cümle kaçırır, daha yavaştır.",
        "ui.llm_model": "LLM modeli (Ollama)",
        "ui.privacy": (
            "Her şey bu bilgisayarda kalır. Veriler: {path}. Tek ağ bağlantısı yerel "
            "Ollama'ya (localhost)."
        ),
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
        "ui.reanalyze": "Yeniden analiz et",
        "ui.transcribe_session": "Oturumu yazıya dök",
        "ui.transcript": "Transkript",
        "ui.download_md": "Markdown",
        "ui.download_json": "JSON",
        "ui.download_txt": "Transkript (.txt)",
        "analyze.title": "Başlık ve etiketler hazırlanıyor...",
        "ui.page_home": "Başlangıç",
        "ui.page_record": "Kayıt",
        "ui.page_upload": "Dosya yükle",
        "ui.page_meetings": "Toplantılar",
        "ui.page_tasks": "Görevlerim",
        "ui.sub_record": "Mikrofon ve bilgisayar sesi ayrı kanallarda kaydedilir.",
        "ui.sub_upload": "Elinizdeki bir ses veya video dosyasını yazıya dökün ve özetleyin.",
        "ui.sub_meetings": "Geçmiş toplantılarınızı arayın, etiketle süzün ve açın.",
        "ui.sub_tasks": (
            "Tüm toplantılardan çıkan işler tek listede. Değişiklikler anında kaydedilir."
        ),
        "ui.home_title": "Toplantıyı siz yapın, notları o tutsun",
        "ui.home_text": (
            "Konuşmayı yazıya döker; özeti, kararları ve kimin ne yapacağını çıkarır. Ses "
            "de metin de bu bilgisayardan çıkmaz."
        ),
        "ui.home_record": "Kayda başla",
        "ui.how_title": "Nasıl çalışır?",
        "ui.how1_t": "Kaydet veya yükle",
        "ui.how1": (
            'Mikrofonunuz "Ben", karşı tarafın sesi "Diğerleri" olarak ayrı kaydedilir. '
            "Hazır bir dosya da yükleyebilirsiniz."
        ),
        "ui.how2_t": "Yazıya dökülür",
        "ui.how2": (
            "Whisper, kayıt sürerken parça parça yazıya döker. Uzun toplantılarda bellek dolmaz."
        ),
        "ui.how3_t": "Analiz edilir",
        "ui.how3": (
            "Yerel dil modeli özeti, kararları ve görevleri çıkarır. Transkriptte dayanağı "
            "olmayan maddeler elenir."
        ),
        "ui.how4_t": "Takip edersiniz",
        "ui.how4": (
            "Görevleri düzenleyin, bitenleri işaretleyin, tarihli olanları takviminize aktarın."
        ),
        "ui.example": "Örnek",
        "ui.example_said": "Konuşulan",
        "ui.example_got": "Çıkan sonuç",
        "ui.example_l1": "Teklif dosyasını kim hazırlıyor?",
        "ui.example_l2": "Elif hazırlasın, cumaya kadar bitsin.",
        "ui.example_task": "Teklif dosyasını hazırla",
        "ui.example_owner": "Elif",
        "ui.example_due": "cuma",
        "ui.ready_title": "Hazır mı?",
        "ui.ready_ollama": "Ollama çalışıyor",
        "ui.ready_ollama_fix": "Ollama kapalı. Uygulamayı açın veya `ollama serve` yazın.",
        "ui.ready_llm": "Dil modeli kurulu: {model}",
        "ui.ready_llm_fix": "Dil modeli eksik. Kurmak için: `ollama pull {model}`",
        "ui.ready_whisper": "Whisper modeli kurulu: {model}",
        "ui.ready_whisper_fix": "Whisper modeli ({model}) ilk kullanımda bir kez indirilir.",
        "ui.recent": "Son toplantılar",
        "ui.upcoming": "Yaklaşan görevler",
        "ui.no_upcoming": "Tarihli açık görev yok.",
        "ui.see_all": "Tümünü gör",
        "ui.open": "Aç",
        "ui.back": "Toplantılara dön",
        "ui.show_more": "Daha fazla göster",
        "ui.search_meetings": "Başlık veya etiket ara",
        "ui.filter_tags": "Etiketler",
        "ui.no_meeting_match": "Bu aramaya uyan toplantı yok.",
        "ui.n_tasks": "{n} açık görev",
        "ui.state_new": "Analiz bekliyor",
        "ui.state_audio": "Yazıya dökülmedi",
        "ui.template": "Toplantı türü",
        "ui.template_help": "Özetin başlıklarını ve Whisper'ın beklediği terimleri belirler.",
        "tpl.general": "Genel",
        "tpl.sprint": "Yazılım sprint",
        "tpl.client": "Müşteri görüşmesi",
        "tpl.legal": "Hukuk / danışmanlık",
        "ui.terms": "İsimler ve özel terimler (isteğe bağlı)",
        "ui.terms_ph": "ör. Kaan, Elif, Yılmaz Holding",
        "ui.terms_help": "Katılımcı ve ürün adlarını yazarsanız Whisper bunları daha doğru yazar.",
        "ui.meeting_date": "Toplantı tarihi",
        "ui.date_help": '"Cuma", "yarın" gibi ifadeler bu tarihe göre hesaplanır.',
        "ui.keep_open": "İşlem bitene kadar bu sayfada kalın.",
        "ui.file_failed": "Dosya işlenemedi: {error}",
        "ui.llm_failed": "Dil modeli yanıt vermedi: {error}",
        "ui.live_busy": (
            "Kayıt sürerken ekran kartı Whisper'a ayrılır. Bu işlem kayıt bitince kullanılabilir."
        ),
        "ui.goto_live": "Kayda dön",
        "ui.done": "Toplantı hazır.",
        "ui.edit": "Düzenle",
        "ui.edit_title": "Toplantıyı düzenle",
        "ui.f_title": "Başlık",
        "ui.f_tags": "Etiketler (virgülle ayırın)",
        "ui.save": "Kaydet",
        "ui.cancel": "Vazgeç",
        "ui.delete": "Sil",
        "ui.delete_title": "Toplantıyı sil",
        "ui.delete_text": (
            '"{title}" kalıcı olarak silinecek: ses kaydı, transkript, özet ve {n} görev. '
            "Bu işlem geri alınamaz."
        ),
        "ui.delete_failed": "Silinemedi. Dosya başka bir programda açık olabilir: {error}",
        "ui.deleted": "Toplantı silindi.",
        "ui.evidence": "Bu görevler nereden çıktı?",
        "ui.tab_chat": "Soru sor",
        "ui.chat_ph": "Bu toplantı hakkında soru sorun",
        "ui.chat_intro": (
            "Yanıtlar yalnızca bu toplantının transkriptine dayanır ve kaydedilmez. Küçük "
            "model yanılabilir; önemli bilgiyi transkriptten doğrulayın."
        ),
        "ui.t_task": "Görev",
        "ui.t_person": "Kişi",
        "ui.t_due": "Tarih",
        "ui.t_left": "Kalan",
        "ui.t_status": "Durum",
        "ui.t_meeting": "Toplantı",
        "status.open": "Açık",
        "status.doing": "Devam ediyor",
        "status.done": "Bitti",
        "ui.left_late": "{n} gün geçti",
        "ui.left_today": "bugün",
        "ui.left_tomorrow": "yarın",
        "ui.left_days": "{n} gün",
        "ui.m_open": "Açık",
        "ui.m_late": "Geciken",
        "ui.m_week": "7 gün içinde",
        "ui.m_done": "Biten",
        "ui.show": "Göster",
        "ui.show_open": "Açık olanlar",
        "ui.show_done": "Bitenler",
        "ui.show_all": "Tümü",
        "ui.everyone": "Herkes",
        "ui.search_tasks": "Görev ara",
        "ui.no_tasks": (
            "Henüz görev yok. Bir toplantı analiz edildiğinde görevler burada toplanır."
        ),
        "ui.no_task_match": "Bu süzgece uyan görev yok.",
        "ui.table_help": (
            "Hücreye tıklayıp düzenleyin. Silmek için satırı seçip çöp kutusuna basın."
        ),
        "ui.add_task": "Görev ekle",
        "ui.ics": "Takvime ekle (.ics)",
        "ui.ics_help": (
            "Tarihi olan açık görevler. Outlook ve Apple Takvim dosyayı doğrudan açar; "
            "Google Takvim'de Ayarlar > İçe aktar ile yüklenir."
        ),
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
        "ui.brand_sub": "Local · Private · Offline",
        "ui.status": "Status",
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
        "ui.whisper_model": "Whisper model",
        "ui.whisper_help": "A larger model misses fewer sentences but is slower.",
        "ui.llm_model": "LLM model (Ollama)",
        "ui.privacy": (
            "Everything stays on this computer. Data: {path}. The only network "
            "connection is to the local Ollama (localhost)."
        ),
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
        "ui.reanalyze": "Re-analyze",
        "ui.transcribe_session": "Transcribe session",
        "ui.transcript": "Transcript",
        "ui.download_md": "Markdown",
        "ui.download_json": "JSON",
        "ui.download_txt": "Transcript (.txt)",
        "analyze.title": "Preparing title and tags...",
        "ui.page_home": "Home",
        "ui.page_record": "Record",
        "ui.page_upload": "Upload",
        "ui.page_meetings": "Meetings",
        "ui.page_tasks": "My tasks",
        "ui.sub_record": "Microphone and computer audio are recorded on separate channels.",
        "ui.sub_upload": "Transcribe and summarize an audio or video file you already have.",
        "ui.sub_meetings": "Search past meetings, filter by tag and open them.",
        "ui.sub_tasks": "Work from every meeting in one list. Changes are saved immediately.",
        "ui.home_title": "You run the meeting, it takes the notes",
        "ui.home_text": (
            "It transcribes the conversation and extracts the summary, the decisions and "
            "who does what. Neither audio nor text leaves this computer."
        ),
        "ui.home_record": "Start a recording",
        "ui.how_title": "How it works",
        "ui.how1_t": "Record or upload",
        "ui.how1": (
            'Your microphone is recorded as "Me" and the other side as "Others". You can '
            "also upload an existing file."
        ),
        "ui.how2_t": "It is transcribed",
        "ui.how2": (
            "Whisper transcribes piece by piece while you record, so long meetings do not "
            "fill the memory."
        ),
        "ui.how3_t": "It is analyzed",
        "ui.how3": (
            "A local language model extracts the summary, decisions and tasks. Items with "
            "no basis in the transcript are dropped."
        ),
        "ui.how4_t": "You follow up",
        "ui.how4": "Edit tasks, tick off finished ones and export dated ones to your calendar.",
        "ui.example": "Example",
        "ui.example_said": "What was said",
        "ui.example_got": "What you get",
        "ui.example_l1": "Who is preparing the proposal?",
        "ui.example_l2": "Elif should do it, by Friday.",
        "ui.example_task": "Prepare the proposal",
        "ui.example_owner": "Elif",
        "ui.example_due": "Friday",
        "ui.ready_title": "Ready to go?",
        "ui.ready_ollama": "Ollama is running",
        "ui.ready_ollama_fix": "Ollama is not running. Open the app or type `ollama serve`.",
        "ui.ready_llm": "Language model installed: {model}",
        "ui.ready_llm_fix": "Language model missing. Install it with: `ollama pull {model}`",
        "ui.ready_whisper": "Whisper model installed: {model}",
        "ui.ready_whisper_fix": "The Whisper model ({model}) is downloaded once, on first use.",
        "ui.recent": "Recent meetings",
        "ui.upcoming": "Upcoming tasks",
        "ui.no_upcoming": "No open tasks with a date.",
        "ui.see_all": "See all",
        "ui.open": "Open",
        "ui.back": "Back to meetings",
        "ui.show_more": "Show more",
        "ui.search_meetings": "Search title or tag",
        "ui.filter_tags": "Tags",
        "ui.no_meeting_match": "No meeting matches this search.",
        "ui.n_tasks": "{n} open tasks",
        "ui.state_new": "Not analyzed",
        "ui.state_audio": "Not transcribed",
        "ui.template": "Meeting type",
        "ui.template_help": "Sets the headings of the summary and the terms Whisper expects.",
        "tpl.general": "General",
        "tpl.sprint": "Software sprint",
        "tpl.client": "Client meeting",
        "tpl.legal": "Legal / consulting",
        "ui.terms": "Names and special terms (optional)",
        "ui.terms_ph": "e.g. Kaan, Elif, Acme Ltd",
        "ui.terms_help": "Whisper spells participant and product names better when you list them.",
        "ui.meeting_date": "Meeting date",
        "ui.date_help": 'Phrases such as "Friday" or "tomorrow" are resolved from this date.',
        "ui.keep_open": "Stay on this page until it finishes.",
        "ui.file_failed": "The file could not be processed: {error}",
        "ui.llm_failed": "The language model did not answer: {error}",
        "ui.live_busy": (
            "While recording, the GPU is reserved for Whisper. This is available after the "
            "recording ends."
        ),
        "ui.goto_live": "Back to recording",
        "ui.done": "The meeting is ready.",
        "ui.edit": "Edit",
        "ui.edit_title": "Edit meeting",
        "ui.f_title": "Title",
        "ui.f_tags": "Tags (comma separated)",
        "ui.save": "Save",
        "ui.cancel": "Cancel",
        "ui.delete": "Delete",
        "ui.delete_title": "Delete meeting",
        "ui.delete_text": (
            '"{title}" will be deleted for good: audio, transcript, summary and {n} '
            "task(s). This cannot be undone."
        ),
        "ui.delete_failed": "Could not delete. A file may be open in another program: {error}",
        "ui.deleted": "Meeting deleted.",
        "ui.evidence": "Where these tasks come from",
        "ui.tab_chat": "Ask",
        "ui.chat_ph": "Ask about this meeting",
        "ui.chat_intro": (
            "Answers use only this meeting's transcript and are not saved. The small model "
            "can be wrong; check important facts in the transcript."
        ),
        "ui.t_task": "Task",
        "ui.t_person": "Person",
        "ui.t_due": "Date",
        "ui.t_left": "Time left",
        "ui.t_status": "Status",
        "ui.t_meeting": "Meeting",
        "status.open": "Open",
        "status.doing": "In progress",
        "status.done": "Done",
        "ui.left_late": "{n} days late",
        "ui.left_today": "today",
        "ui.left_tomorrow": "tomorrow",
        "ui.left_days": "{n} days",
        "ui.m_open": "Open",
        "ui.m_late": "Overdue",
        "ui.m_week": "Next 7 days",
        "ui.m_done": "Done",
        "ui.show": "Show",
        "ui.show_open": "Open",
        "ui.show_done": "Done",
        "ui.show_all": "All",
        "ui.everyone": "Everyone",
        "ui.search_tasks": "Search tasks",
        "ui.no_tasks": "No tasks yet. They are collected here once a meeting is analyzed.",
        "ui.no_task_match": "No task matches this filter.",
        "ui.table_help": "Click a cell to edit it. To delete, select the row and press the bin.",
        "ui.add_task": "Add task",
        "ui.ics": "Add to calendar (.ics)",
        "ui.ics_help": (
            "Open tasks that have a date. Outlook and Apple Calendar open the file "
            "directly; in Google Calendar use Settings > Import."
        ),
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
