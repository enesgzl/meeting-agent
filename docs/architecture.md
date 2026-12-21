# Architecture and design notes

This file is for contributors. It explains how the code is laid out and why some
decisions were made. Several decisions came from problems observed while developing on
Windows 11 with an RTX 3050 Ti (4 GB). Those are marked *(observed)*.

## Package layout

| Module | Responsibility |
|---|---|
| `config.py` | pydantic-settings. Precedence: TOML file → `MEETING_AGENT_*` env vars → CLI overrides. Rejects a non-localhost `llm.base_url`. |
| `i18n.py` | tr/en message tables with identical keys, which a test enforces. |
| `schemas.py` | Pydantic models for transcripts, the LLM output, the analysis result and session metadata. |
| `audio/` | `devices` (PyAudioWPatch), `channel` (downmix, soxr resampling, gap filling), `writer` (crash-safe segment WAVs), `recorder` (threads, `session.json`, recovery). |
| `transcribe/` | `whisper` (faster-whisper wrapper), `session` (per-segment cache, `LiveTranscriber`), `merge` (two channels → one transcript, echo filter), `benchmark`. |
| `analyze/` | `chunking` (time windows), `llm` (Ollama client), `prompts`, `extract` (per-window grounding), `evidence` (fuzzy matching), `reduce` (dedupe, supersede, summary), `analyzer` (orchestration + caches). |
| `evaluation.py` | Matches action items against ground truth: precision, recall, owner/due accuracy. |
| `export.py`, `ics.py` | Markdown, JSON and iCalendar output. |
| `power.py` | Blocks sleep during work and opts out of Windows power throttling. |
| `store.py` | SQLite (`meetings.db`): tasks, titles, tags and the user's edits. |
| `dates.py` | Turns spoken due dates into calendar days, without the LLM. |
| `templates.py` | Meeting types: summary headings and Whisper terms. |
| `library.py` | The meeting archive: lists, filters, loads and deletes sessions. |
| `api/` | FastAPI server for the UI: `app` (routes, local-only guard), `jobs` (background work, GPU lock), `live` (the running recording), `media` (playback file, waveform), `state` (preferences), `views` (JSON shapes). |
| `web/` | The built UI. Generated from `frontend/`, committed so that users need no Node.js. |
| `cli.py` | Typer CLI. It calls the same functions as the API. |

The UI source is in `frontend/`: React, TypeScript, Vite, Tailwind CSS, TanStack Query.

## Recording

- **Each channel is written as 16 kHz mono 30 s segments.**
  - A segment is first written as `NNNNNN.wav.part` and flushed after every write.
  - It is renamed when it is finished.
  - After a crash, at most the current segment is incomplete. `recover` rewrites its
    header and renames it.
- **Segments are cut at a quiet 20 ms frame** (up to `segment_max_extra_seconds`
  late), so words are rarely split.
- **WASAPI loopback sends no buffers while nothing is playing** *(observed)*. The channel
  processor fills the gap with silence based on arrival time, so both channels stay
  aligned to the session clock.
- **`session.json` stores each channel's start time and the start offset of every
  segment.** The transcript timestamps are built from these offsets.

## Transcription

- **faster-whisper settings:**
  - `vad_filter=True`;
  - `condition_on_previous_text=False`, which avoids hallucination loops carrying over
    between segments;
  - `beam_size=1`;
  - `int8_float16` on CUDA, `int8` on CPU.
- **Model names were checked against `faster_whisper.available_models()` in the
  installed version.** The `distil-*` models are English-only, so they are not offered
  for Turkish.
- **Loading is local-first.** faster-whisper contacts Hugging Face on every load unless
  `local_files_only=True` *(observed)*. The model is loaded from the cache first and
  downloaded only if it is missing and `allow_download` is set.
- **All Whisper work for a session runs on one thread.** Releasing a CTranslate2 model
  on a different thread from the one that created it crashed the process at exit with
  `0xC0000409` *(observed)*. `LiveTranscriber` owns that thread. The final transcript and
  the release of the model are also queued on it.
- **Silent segments are skipped** before Whisper runs. Each segment's result is cached
  under `transcripts/<channel>/<index>.json`. A transcript is therefore ready about one
  segment after stopping, and re-running a session costs nothing.
- **Echo filter.** Without headphones the mic picks up the other side *(observed)*. A mic
  segment is dropped when it fuzzy-matches (`partial_ratio ≥ 80`) the system text within
  ±2 s. The system texts in that range are joined first, because Whisper cuts the two
  channels at different points.

- **Long uploads are decoded in blocks.** Files over 10 minutes are cut at a quiet moment
  about every 5 minutes. Peak process memory was the same for a 15- and a 25-minute file
  *(observed)*.
- **Whisper terms are passed as a sentence, not a list.** With a bare comma list Whisper
  copied the style and dropped full stops *(observed)*.

## VRAM budget

Whisper and the LLM are never resident at the same time:

1. The transcriber's `close()` unloads the CTranslate2 model and runs `gc`.
2. Only then does analysis start.
3. Ollama loads the model with an explicit `keep_alive` and `num_ctx`.

`benchmark` runs each model in a fresh subprocess and reports the device-wide NVML peak
delta. On Windows (WDDM), NVML cannot report per-process usage.

## Power management

`power.py` handles two Windows behaviours that broke long sessions *(observed)*:

- **Sleep.** A laptop with a 5-minute sleep timeout went to standby during a long run, because
  talking is not keyboard input. A recording now blocks sleep and keeps the screen on. A job
  blocks sleep only.
- **Power throttling.** Windows slowed the process down while it ran in the background: the
  same one-minute clip took 12-15 s instead of 3.6-4.2 s with `medium`. The process opts out.
  Benchmarks taken without this opt-out are not comparable.

## Analysis

1. **Windows.** The transcript is split into `window_minutes` windows that overlap by
   `overlap_seconds`. Each line is numbered (`L12 Ben: ...`) so the model can point at
   it. The window size is checked against `num_ctx`.
2. **Extraction.** One Ollama `/api/chat` call per window:
   - It uses `format=<JSON schema>` and a fixed `seed`.
   - The output is streamed so the UI shows progress.
   - In the schema, the quote comes before the task text, so the model commits to
     evidence first.
   - The lists have `maxItems`. qwen2.5:3b was observed repeating one item until
     `num_predict` ran out, which truncates the JSON.
   - On a schema failure there is one retry. The broken answer is not sent back,
     because that continues the loop.
3. **Grounding** (`extract.ground_window`):
   - The evidence quote must fuzzy-match a line of the window, or two adjacent lines,
     with a score of at least `evidence_min_score`. Prefixes such as `L12` and
     `Speaker:` are removed before matching.
   - The item text must share a word stem with its evidence line. For action items the
     neighbouring line also counts. The 3B model sometimes paired a real quote with an
     unrelated sentence *(observed)*.
   - An owner must be named within ±1 line and a due date within ±2 lines. Otherwise the
     field is set to null.
   - "Ben" is kept only if Ben spoke the line. The label "Diğerleri" is never an owner.
   - Numbers in the item that are not in the transcript add a warning; Turkish number
     words count as numbers. The model invented figures *(observed)*.
   - The timestamp comes from the matched segment, not from the model.
4. **Reduce.**
   - Duplicates coming from overlapping windows are merged.
   - When two statements about the same task disagree on owner or due date, the later
     one wins and `changes` records the old value.
   - When there are at least two decisions, one LLM call marks earlier decisions that a
     later one replaced. A topic-overlap check guards it.
   - A final streamed call writes the summary from the per-window notes.
   - One call writes a title and tags. The title is cut at the first word that is not in
     the transcript; the 3B model invented words *(observed)*.
   - With a template, one call assigns existing notes to its headings. The template is
     **not** part of the extraction prompt: its wording leaked into the results
     *(observed)*.
5. **Caches and budget.**
   - Each window result and the final analysis are cached under a key built from:
     - the transcript;
     - the model and its options;
     - `PROMPT_VERSION`;
     - the language and thresholds.
   - Every LLM call is logged with tokens and timings, and counts against
     `max_calls_per_run`.

## Store and UI

- **`analysis.json` stays the record of what the LLM said.** `store.py` imports its tasks
  once per analysis. A task the user edited or deleted is not overwritten by a later
  analysis, and exports use the edited data.
- **The server owns all work; a browser tab only watches.** Recordings and jobs live in the
  Python process, so reloading or closing the tab does not stop them. Every tab reads the
  same state from one server-sent event stream (`/api/events`).
- **One lock guards the GPU** (`Hub.gpu`). A recording, a job and a chat answer exclude each
  other. A second request gets HTTP 409 and the UI says what is running.
- **`/api/status` and `/api/health` are separate.** Checking Ollama and the model cache took
  about 3 s on the first call *(observed)*, so the page does not wait for it.
- **Playback** uses one mixed `playback.wav`, and the waveform is reduced to 600 bars. Both
  are built on first use and cached in the session folder.
- **Microphone warnings** depend on the loudest level of the whole recording. A participant
  who only listens for a while is not told that the microphone is broken.

### Local-only guard

The server listens on `127.0.0.1`, but any website open in the same browser can send
requests there. Therefore:

- the `Host` header must be a local name, which stops DNS rebinding;
- `Origin`, when present, must be the app itself, and cross-site API requests are refused;
- a Content-Security-Policy allows only the app's own files, so the UI cannot load anything
  from the internet.

### Why a browser page and not a desktop app

A desktop shell would add an installer, code signing and a second runtime. It would not make
transcription faster or give access to anything new: audio is captured in Python either way.

## Testing

- Unit tests use a scripted fake LLM (`tests/fake_llm.py`), fake audio backends and fake
  Whisper factories, so CI needs no GPU, no audio device and no Ollama.
- The markers `gpu` / `ollama` are reserved for tests that need real hardware; there are none
  yet. Use `benchmark` and `eval` to check the real models.
- The API is tested through FastAPI's test client with the same fakes, from upload or recording
  to the finished meeting. Frontend helpers are tested with Vitest; CI also type-checks and
  builds the UI.
- Synthetic Turkish fixtures live in `tests/fixtures/`. `scripts/make_tts_sample.ps1`
  generates TTS audio for benchmarking and evaluation.
