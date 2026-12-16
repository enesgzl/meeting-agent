# Evaluation / Değerlendirme

`meeting-agent eval [DIR]` scores extracted **action items** against hand-written ground
truth (precision, recall, F1, owner and due accuracy) and, when a case has audio and a
reference transcript, the **word error rate** (WER, via `jiwer`).

## Case format / Vaka biçimi

One folder per case; any folder containing `gold.json` is a case:

```
eval/
  recordings/            # your own audio (gitignored), referenced from case.json
  examples/
    sprint_tr/           # transcript-only case (tests the LLM stage alone)
      gold.json
      transcript.txt
    tts_tr/              # audio case (end-to-end: Whisper + LLM, plus WER)
      gold.json
      case.json
      transcript.txt
      audio.wav          # generated, not committed
  my_meeting_01/
    gold.json
    case.json            # {"audio": "../recordings/meeting01.m4a"}  or a session dir
    transcript.txt       # optional, hand-corrected -> enables WER
```

`gold.json`:

```json
{
  "notes": "free text",
  "action_items": [
    {"task": "Raporu hazırla", "owner": "Ayşe", "due": "cuma"},
    {"task": "Alternatif teklifleri araştır", "owner": null, "due": null}
  ]
}
```

Rules for writing ground truth / Doğru cevapları yazarken:

- Write the **final** state: if the owner or deadline changed during the meeting, use the
  last one.
- `owner` / `due` are `null` when nobody / no deadline was stated. Use `"Ben"` for tasks the
  recording person took on.
- Leave out things that were explicitly deferred ("sonra bakarız").

`transcript.txt` uses the same format the tool writes: `[HH:MM:SS] Speaker: text`.

## How scoring works / Puanlama

- Predicted and gold tasks are matched one-to-one, greedily by descending
  `token_set_ratio` of the normalized task text; pairs below `--threshold` (default 60) do
  not count. Fuzzy text matching is a proxy: check `--verbose` output when numbers look off.
- Precision = matched / predicted, recall = matched / gold. Owner/due accuracy is computed
  over matched pairs (`null` must match `null`; Turkish suffixes are tolerated).
- Totals are micro-averaged. Reports are saved as JSON under `<data_dir>/eval/reports/`.
- Analysis results are cached, so re-running with the same model and prompts is instant;
  change `--model` (or the prompts) to compare.

## Examples / Örnekler

```powershell
meeting-agent eval eval\examples\sprint_tr -v
powershell -ExecutionPolicy Bypass -File scripts\make_tts_sample.ps1 `
  -TextFile tests\fixtures\tts_sample_tr.txt -Out eval\examples\tts_tr\audio.wav
meeting-agent eval eval\examples -v
```

Both examples are **synthetic** (written dialogue / text-to-speech). They are useful for
regression checks, not as a measure of real-meeting quality. Add your own recordings for
that.
