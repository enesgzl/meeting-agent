<p align="center"><img src="docs/logo.svg" width="88" alt="meeting-agent logo"></p>

# meeting-agent

**Türkçe** · [English](#english)

Windows için tamamen yerel (çevrimdışı) bir toplantı ve sesli not asistanı. Mikrofonu ve
sistem sesini (WASAPI loopback) iki ayrı kanal olarak kaydeder, faster-whisper ile
yazıya döker, yerel bir LLM (Ollama) ile özet, kararlar ve görevler çıkarır. Bulut API'si,
telemetri ve hesap gerektirmez. Ağ trafiği yalnızca `localhost`'taki Ollama'ya gider.

- **Türkçe öncelikli**, İngilizce arayüz ve istemler (`ui_language = "en"`).
- **4 GB VRAM** için tasarlandı: Whisper ve LLM hiçbir zaman aynı anda GPU'da değildir.
  Whisper, analizden önce bellekten çıkarılır.
- **Kanıta dayalı çıktı:** her karar ve görev, transkriptte bulanık eşleştirmeyle
  doğrulanan bir alıntı (`evidence_quote`) ve zaman damgası taşır. Doğrulanamayan maddeler
  atılır. Konuşmada geçmeyen sorumlu veya tarih silinir, uydurulmaz.
- **Hızlı:** kayıt sürerken 30 saniyelik parçalar arka planda yazıya dökülür. VAD
  filtresi, int8 hesaplama, akışlı LLM çıktısı, her aşama için ilerleme ve oturum
  önbelleği kullanılır.

## Arayüz

![Toplantı ekranı: oynatıcı, özet ve transkript](docs/meeting.png)

| Başlangıç | Görevler |
|---|---|
| ![Başlangıç ekranı](docs/home.png) | ![Görev panosu](docs/tasks.png) |

Ekran görüntülerindeki toplantılar uydurmadır.

`meeting-agent ui` tarayıcıda yerel bir React uygulaması açar. Node.js gerekmez: derlenmiş
arayüz paketle gelir.

| Sayfa | Ne yapar |
|---|---|
| **Başlangıç** | Uygulamanın nasıl çalıştığını anlatır, eksik kurulumu gösterir, son toplantıları ve yaklaşan görevleri listeler. |
| **Kayıt** | Mikrofonu ve sistem sesini kaydeder, konuşmayı canlı olarak yazıya döker. Mikrofon seçilir, ses düzeyi canlı görünür, ses gelmiyorsa veya kısıksa uyarı çıkar. |
| **Dosya yükle** | Hazır ses veya video dosyasını işler. Uzun dosyalar 5 dakikalık bloklarla okunur. |
| **Toplantılar** | Arama ve etiket süzgeci. Toplantı içinde ses oynatıcı, özet, görevler, kararlar, transkript ve soru sorma; başlık/etiket düzenleme, silme, `.md` / `.json` / `.txt` / `.ics` indirme. |
| **Görevler** | Bütün toplantıların görevleri üç sütunlu panoda. Kart sürüklenir; kişi ve tarih kartın üstünde değiştirilir. |
| **Ayarlar** | Dil, Whisper modeli, özet modeli ve verilerin yeri. |

- **İki ses, tek zaman çizgisi:** mikrofon çizginin üstünde, karşı taraf altında görünür. Karar
  ve görevler söylendikleri ana iğnelenir. İğneye veya transkript satırına tıklayınca ses oradan çalar.
- **Kayıt ve işler sunucuda yürür:** sekmeyi kapatmak veya yenilemek onları durdurmaz.

- **Toplantı türü** (genel, yazılım sprint, müşteri görüşmesi, hukuk/danışmanlık) özetin
  başlıklarını ve Whisper'a verilen terim listesini değiştirir. Katılımcı adlarını da
  yazarsanız adların doğru yazılma olasılığı artar.
- **Başlık ve etiketleri** LLM üretir. Konuşmada geçmeyen kelimeler kırpılır.
- **Görev tarihleri** ("cuma", "28 Aralık") toplantı gününe göre kodla hesaplanır, LLM'e
  bırakılmaz. Belirsiz ifadeler boş kalır.
- **Düzenlemeleriniz kalıcıdır:** `meetings.db` (SQLite) içinde tutulur ve toplantıyı
  yeniden analiz etmek onları silmez.
- **Takvim:** `.ics` dosyası Outlook, Google Takvim ve Apple Takvim'e içe aktarılır.

## Mimari

```mermaid
flowchart LR
    subgraph Kayıt
        MIC[Mikrofon] --> CH1[ChannelProcessor<br/>16 kHz mono]
        LB[Sistem sesi<br/>WASAPI loopback] --> CH2[ChannelProcessor<br/>16 kHz mono]
        CH1 --> W1[30 sn WAV parçaları<br/>mic/]
        CH2 --> W2[30 sn WAV parçaları<br/>system/]
        W1 & W2 --> META[session.json<br/>kanal başlangıç zamanları]
    end
    subgraph Yazıya dökme
        W1 & W2 --> LT[LiveTranscriber<br/>faster-whisper, tek iş parçacığı]
        LT --> SC[(parça önbelleği)]
        SC --> MERGE[Birleştir + eko filtresi<br/>Ben / Diğerleri]
        MERGE --> TR[transcript.json / .txt]
    end
    subgraph Analiz
        TR --> WIN[5–8 dk pencereler<br/>örtüşmeli]
        WIN --> LLM[Ollama<br/>JSON şeması]
        LLM --> GND[Kanıt doğrulama<br/>bulanık eşleştirme]
        GND --> RED[Birleştirme<br/>tekrarlar + en son ifade kazanır]
        RED --> OUT[summary.md / summary.json]
    end
    LT -. Whisper kapatılır .-> LLM
```

Ayrıntılar ve ölçülerek varılan tasarım kararları: [docs/architecture.md](docs/architecture.md).

## Kurulum (Windows 10/11)

Gereksinimler:
- Python 3.11+;
- [Ollama](https://ollama.com/download);
- isteğe bağlı olarak bir NVIDIA GPU.

CUDA Toolkit ve FFmpeg gerekmez. CUDA kütüphaneleri pip ile gelir, ses çözme işini
PyAV yapar.

```powershell
git clone <repo-url> meeting-agent
cd meeting-agent
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Hepsi: yazıya dökme + kayıt + arayüz + değerlendirme
pip install -e ".[transcribe,audio,ui,eval]"
# NVIDIA GPU varsa CUDA kütüphaneleri (~1 GB) ve VRAM ölçümü:
pip install -e ".[cuda]"

ollama pull qwen2.5:3b
meeting-agent doctor        # Python, GPU, Ollama ve paketleri kontrol eder
```

Whisper modeli ilk kullanımda Hugging Face'ten indirilir (varsayılan `large-v3-turbo` yaklaşık 1,6 GB) ve
önbelleğe alınır. Sonraki açılışlar ağa çıkmadan yerel dosyadan yüklenir. Tamamen
çevrimdışı çalışmak için modeli bir kez indirdikten sonra `whisper.allow_download = false`
ayarını yapın.

Ekstralar:

| Ekstra | İçerik |
|---|---|
| `transcribe` | faster-whisper |
| `cuda` | nvidia-cublas-cu12, nvidia-cudnn-cu12, nvidia-ml-py |
| `audio` | PyAudioWPatch (WASAPI loopback), soxr |
| `ui` | FastAPI, uvicorn |
| `eval` | jiwer (WER) |
| `dev` | pytest, ruff |

## Kullanım

```powershell
meeting-agent devices                       # mikrofon ve loopback cihazlarını listeler
meeting-agent record                        # kaydet, canlı yazıya dök, durunca özetle (Ctrl+C)
meeting-agent record --duration 600 --mic "USB"
meeting-agent transcribe toplanti.m4a       # yalnızca yazıya dökme
meeting-agent analyze <oturum>\transcript.json
meeting-agent process toplanti.m4a          # yazıya dök → Whisper'ı kapat → analiz et
meeting-agent process toplanti.m4a --template sprint --terms "Kaan, Elif, Kubernetes"
meeting-agent recover <oturum-klasörü>      # çökme sonrası yarım parçaları onarır
meeting-agent benchmark ornek.wav --models tiny,base,small,medium --reference ornek.txt
meeting-agent eval eval\examples -v         # görev kesinlik/duyarlılık (+WER)
meeting-agent ui                            # http://127.0.0.1:8501
```

Çıktılar oturum klasöründe bulunur (varsayılan `%LOCALAPPDATA%\meeting-agent\sessions\<tarih>`):

- `mic/`, `system/`: WAV parçaları;
- `session.json`;
- `transcript.json`, `transcript.txt`;
- `summary.md`, `summary.json`.

Loglar ve aşama süreleri JSON satırları olarak `logs\meeting_agent.jsonl` dosyasına yazılır.

### Ayarlar

`meeting_agent.example.toml` dosyasını `meeting_agent.toml` adıyla kopyalayın, ya da
`--config` ile başka bir dosya gösterin. Her ayar ortam değişkeniyle de verilebilir:

```powershell
$env:MEETING_AGENT_LLM__MODEL = "qwen2.5:7b"
$env:MEETING_AGENT_WHISPER__MODEL_SIZE = "small"
$env:MEETING_AGENT_DATA_DIR = "D:\ToplantiVerisi"
meeting-agent config        # geçerli ayarları gösterir
```

`llm.base_url` yalnızca `localhost` / `127.0.0.1` kabul eder. Uzak bir adres verilirse
program açılmaz.

## Gizlilik ve rıza (KVKK)

- **Kayıt öncesi herkesin onayını alın.** Toplantı kaydı kişisel veri işlemektir. 6698
  sayılı KVKK ve birçok ülkenin mevzuatı katılımcıların bilgilendirilmesini, çoğu durumda
  açık rızasını gerektirir. Gizli kayıt Türkiye'de suç oluşturabilir (TCK 133). Bu araç
  hukuki danışmanlık yerine geçmez. Kurumunuzun politikasına uyun.
- Kayıt başladığında CLI ve arayüz açık bir "kayıt başladı" uyarısı gösterir. Arayüz
  kayıttan önce bir onay kutusu ister.
- **Sistem sesi kaydı, bilgisayardan çıkan tüm sesi kapsar:** bildirimler, müzik, diğer
  uygulamalar. Kayıt sırasında ilgisiz ses çalmayın.
- Tüm veriler (ses, transkript, özet, log) yerelde, `data_dir` altında tutulur. Bir
  toplantıyı arayüzden silmek sesini, transkriptini, özetini ve görevlerini siler. Saklama
  süresini siz belirlersiniz.
- Ağa yalnızca şunlar çıkar: `localhost`'taki Ollama ve ilk kullanımda Whisper modelinin
  indirilmesi. Arayüz yalnızca `127.0.0.1`'i dinler ve başka web sitelerinden gelen
  istekleri reddeder.
- Arayüz yazı tipleri (Bricolage Grotesque, Hanken Grotesk; SIL OFL 1.1) projeyle
  birlikte gelir (lisanslar: `src/meeting_agent/web/licenses`). Arayüz internetten hiçbir dosya çekmez.

## Ölçümler

Aşağıdaki tablo **kendi donanımınızda ölçtüğünüz değerler** içindir. Burada tahmini ya
da örnek değer yoktur. Doldurmak için:

```powershell
meeting-agent benchmark ornek.wav --models tiny,base,small,medium --reference ornek.txt
meeting-agent eval eval\examples
```

Komutlar sonuçları JSON olarak da kaydeder. `RTF` = işlem süresi / ses süresi; 1'in
altı gerçek zamandan hızlı demektir. `VRAM Δ`, ölçüm öncesine göre cihaz genelindeki
tepe artıştır.

| Donanım | Model | compute_type | Yükleme (s) | RTF | VRAM Δ (MiB) | WER |
|---|---|---|---|---|---|---|
| | | | | | | |

| Vaka | LLM | P | R | F1 | Sorumlu doğruluğu | Tarih doğruluğu |
|---|---|---|---|---|---|---|
| | | | | | | |

Kendi kayıtlarınızla değerlendirme yapmak için: [eval/README.md](eval/README.md).

## Sınırlamalar

- **Mikrofon sesi sonucu belirler:** uzak, yankılı veya gürültülü seste kelimeler yanlış
  yazılır. Mikrofona yakın konuşun, kulaklık kullanın.
- **Konuşmacı ayrımı yok:** yalnızca iki etiket vardır. Mikrofon "Ben", sistem sesi
  "Diğerleri" olarak işaretlenir. Karşı taraftaki kişiler ayrılmaz.
- **Küçük LLM kalitesi:** 4 GB VRAM'e sığan qwen2.5:3b ile şu hatalar gözlendi:
  - alıntıyı yeniden yazma;
  - transkriptte olmayan sayı üretme;
  - alıntıyla ilgisiz görev metni;
  - aynı maddeyi döngüyle tekrarlama.

  Kanıt doğrulama bunların çoğunu eler, ama bazı gerçek görevler de kaçabilir.
  Ekran kartınız izin veriyorsa `qwen2.5:7b` deneyin. Sayı içeren maddeler
  transkriptte yoksa ⚠️ ile işaretlenir.
- **Terim listesi sınırlı yardımcı olur:** geliştirme sırasında denenen kayıtlarda şablon
  terimleri transkripti ölçülebilir biçimde iyileştirmedi, katılımcı adları ise iyileştirdi.
  Model boyutu daha etkilidir: `medium`, `small`'un kaçırdığı cümleleri yakaladı.
  Bilgisayarınız yavaş kalırsa `small` seçin.
- **Varsayılan model `large-v3-turbo`,** çünkü gürültüde `medium`'dan iyi çıktı. RTX 3050 Ti'de, yapay olarak yankı ve gürültü
  eklenmiş tek bir sentetik Türkçe kayıtta (3 deneme ortalaması) WER 0,15'ten 0,12'ye, daha ağır
  koşulda 0,37'den 0,31'e indi; RTF 0,058 yerine 0,026 oldu. Gerçek mikrofonla ölçülmedi.
- **Ekran kayıt boyunca açık kalır:** bilgisayar uykuya geçerse kayıt kesileceği için uyku
  engellenir. Kapağı kapatmak yine de uyutabilir.
- **Görev durumu elle değişir:** LLM bir görevin bitip bitmediğini tahmin etmez.
- **Özet doğrulanmaz:** kararlar ve görevler kanıtla doğrulanır, serbest metin özet
  doğrulanmaz.
- **Eko filtresi sezgiseldir:** hoparlör kullanıldığında mikrofon karşı tarafı da duyar.
  Bu satırlar metin benzerliğiyle elenir. En iyi sonuç için kulaklık kullanın.
- **Yalnızca Windows:** WASAPI loopback'e dayanır. Yazıya dökme ve analiz komutları
  diğer platformlarda da çalışır, CI bunları Ubuntu'da test eder.
- Sessizken loopback veri göndermez. Bu boşluklar oturum saatine göre sessizlikle
  doldurulur.

## Geliştirme

```powershell
pip install -e ".[dev,eval,audio,ui]"
ruff check . ; ruff format --check .
pytest                                 # GPU, Ollama ve ses aygıtı gerektirmez
```

Arayüzü değiştirmek için Node.js 24 kullanın:

```powershell
cd frontend
npm ci
npm run dev                            # http://127.0.0.1:5173, `meeting-agent ui` de açık olmalı
npm run typecheck ; npm test
npm run build                          # src/meeting_agent/web klasörünü yeniler, commit'leyin
```

Lisans: [MIT](LICENSE).

---

<a id="english"></a>
## English

A fully local (offline) meeting and voice-note assistant for Windows. It:

- records the microphone and system audio (WASAPI loopback) as two channels;
- transcribes them with faster-whisper;
- extracts a summary, decisions and action items with a local LLM through Ollama.

No cloud APIs, no telemetry, no accounts. The only network traffic goes to Ollama on
`localhost`.

- **Turkish first**, with English UI and prompts (`ui_language = "en"`).
- **Built for 4 GB of VRAM.** Whisper and the LLM are never on the GPU together: Whisper
  is unloaded before analysis.
- **Grounded output.** Every decision and action item carries an `evidence_quote` and a
  timestamp, fuzzy-matched against the transcript. Items that cannot be matched are
  rejected. An owner or due date not stated nearby is set to null, never invented.
- **Fast:**
  - 30 s segments are transcribed in the background while recording;
  - VAD filtering and int8 compute;
  - streamed LLM output and per-stage progress;
  - per-session caches.

See the Mermaid diagram above and [docs/architecture.md](docs/architecture.md).

### The UI

`meeting-agent ui` opens a local React app in the browser. Node.js is not needed: the built UI
ships with the package.

- **Home** explains how the app works, shows what is missing from the setup, and lists
  recent meetings and upcoming tasks.
- **Record** captures both channels and transcribes them live. You pick the microphone, see its
  level, and are warned when it is silent or too quiet.
- **Upload** processes an audio or video file. Long files are read in 5-minute blocks.
- **Meetings** has search and a tag filter. A meeting has a player and shows its summary, tasks, decisions
  and transcript, answers questions about itself, and exports `.md`, `.json`, `.txt` and `.ics`.
- **Tasks** is a three-column board with the tasks of every meeting. Drag a card, or edit the
  person and date on it.
- **Settings** has the language, both models and the data location.

Things to know:

- **Two voices, one timeline:** your microphone is above the line and the others are below it.
  Decisions and tasks are pinned to the moment they were said. Click a pin or a transcript
  line to play from there.
- **The server runs recordings and jobs.** Closing or reloading the tab does not stop them.
- The **meeting type** (general, sprint, client call, legal) sets the headings of the
  summary and the terms given to Whisper. Adding participant names helps to spell them.
- The LLM writes the **title and tags**. Words nobody said are cut.
- **Due dates** are computed in code from the meeting day. Unclear phrases stay empty.
- **Your edits** are kept in `meetings.db` (SQLite) and survive a re-analysis.

### Install (Windows 10/11)

Requirements:
- Python 3.11+;
- [Ollama](https://ollama.com/download);
- optionally an NVIDIA GPU.

No CUDA Toolkit and no FFmpeg are needed: the CUDA libraries come from pip and PyAV
decodes audio.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[transcribe,audio,ui,eval]"
pip install -e ".[cuda]"          # NVIDIA GPU only (~1 GB of CUDA libraries)
ollama pull qwen2.5:3b
meeting-agent doctor
```

The Whisper model is downloaded from Hugging Face on first use, then loaded from the
local cache without network access. Set `whisper.allow_download = false` to forbid
downloads entirely.

### Usage

The commands are listed in the Turkish section above.

- `record` captures audio and transcribes it live, then summarizes after stopping (Ctrl+C).
- `process` runs file → transcript → analysis.
- `--template general|sprint|client|legal` and `--terms "names, products"` tune a meeting.
- `ui` serves the app on `127.0.0.1` and opens the browser.
- `benchmark` measures load time, RTF, peak VRAM and WER.
- `eval` reports action-item precision/recall against hand-written ground truth.

Configure with `meeting_agent.toml` (copy the example), `--config`, or environment
variables such as `MEETING_AGENT_LLM__MODEL=qwen2.5:7b`.

Outputs live in `%LOCALAPPDATA%\meeting-agent\sessions\<timestamp>`. Structured logs
with per-stage timings are written to `logs\meeting_agent.jsonl`.

### Privacy and consent

- **Get everyone's consent before recording.** Recording a meeting processes personal
  data. Laws such as KVKK (Turkey) and GDPR (EU) require informing participants and often
  their explicit consent. This tool is not legal advice.
- A clear "recording started" notice is shown. The UI asks for a consent checkbox first.
- System-audio capture records **everything** the computer plays.
- All data stays local under `data_dir`. Deleting a meeting in the UI
  erases its audio, transcript, summary and tasks.
- Network access is limited to:
  - Ollama on `localhost`;
  - the one-time Whisper model download.

  The UI listens on `127.0.0.1` only and refuses requests coming from other websites.
- The UI fonts (Bricolage Grotesque, Hanken Grotesk; SIL OFL 1.1) are bundled, with their
  licences in `src/meeting_agent/web/licenses`. The UI loads nothing from the internet.

### Measurements

The benchmark tables in the Turkish section are intentionally empty. Fill them **only
with values measured on your hardware**, using `meeting-agent benchmark` and
`meeting-agent eval`. See [eval/README.md](eval/README.md) to evaluate on your own
recordings.

### Limitations

- **The microphone decides the result.** Distant, echoing or noisy speech gives wrong words.
  Speak close to the microphone and use headphones.
- **No speaker diarization:** the mic is labelled "Ben" (me) and system audio
  "Diğerleri" (others).
- **qwen2.5:3b quality.** Observed failures:
  - paraphrased quotes;
  - invented numbers;
  - unrelated task text;
  - repetition loops.

  Grounding rejects most of these, but some real items get dropped too. Use a 7B
  model if your GPU allows.
- **Term lists help little.** In the recordings tried during development, template terms
  did not measurably improve the transcript; participant names did. If sentences are
  missing, model size matters more: `medium` caught sentences that `small`
  missed. Choose `small` if your computer is too slow.
- **The default is `large-v3-turbo`,** because it did better than `medium` in noise. On an RTX 3050 Ti, with echo and noise added to one
  synthetic Turkish recording (mean of 3 runs), WER fell from 0.15 to 0.12, and from 0.37 to 0.31
  in the harder case; RTF was 0.026 instead of 0.058. Not measured with a real microphone.
- **The screen stays on while recording.** Sleep would cut the recording, so it is blocked.
  Closing the lid may still put the computer to sleep.
- **Task status is set by hand.** The LLM does not guess whether a task is finished.
- **The summary itself is not grounded.** Decisions and action items are.
- **The echo filter (speaker bleed into the mic) is heuristic.** Headphones work best.
- **Windows only for recording**, since it relies on WASAPI loopback. Transcription and
  analysis are cross-platform.

### Development

The commands are in the Turkish section (Geliştirme). The UI source is in `frontend/` and needs
Node.js 24. `npm run build` refreshes `src/meeting_agent/web`, which is committed.

License: [MIT](LICENSE).
