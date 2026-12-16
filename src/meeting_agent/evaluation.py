"""Evaluation: action-item precision/recall against hand-written ground truth, optional WER.

Case directory layout (see eval/README.md):

    <case>/
      gold.json          required: {"action_items": [{"task", "owner", "due"}, ...]}
      transcript.txt     optional: reference transcript "[HH:MM:SS] Speaker: text"
      case.json          optional: {"audio": "<file or session dir>", "language": "tr"}

With audio: the audio is transcribed (cached), WER is computed against transcript.txt if
present, and the analysis runs on the ASR transcript (realistic end-to-end score).
Without audio: the analysis runs on transcript.txt (isolates the LLM stage).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, Field
from rapidfuzz import fuzz

from meeting_agent.schemas import ActionItem, Transcript
from meeting_agent.text import normalize

DEFAULT_MATCH_THRESHOLD = 60.0


class GoldItem(BaseModel):
    task: str
    owner: str | None = None
    due: str | None = None


class GoldFile(BaseModel):
    action_items: list[GoldItem] = Field(default_factory=list)
    notes: str | None = None


class CaseConfig(BaseModel):
    audio: str | None = None
    language: str | None = None


@dataclass
class Match:
    gold: GoldItem
    pred: ActionItem
    score: float

    @property
    def owner_ok(self) -> bool:
        return _same_field(self.gold.owner, self.pred.owner)

    @property
    def due_ok(self) -> bool:
        return _same_field(self.gold.due, self.pred.due)


@dataclass
class CaseResult:
    name: str
    gold: int
    predicted: int
    matches: list[Match] = field(default_factory=list)
    missed: list[GoldItem] = field(default_factory=list)
    extra: list[ActionItem] = field(default_factory=list)
    wer: float | None = None
    source: str = "transcript"  # "transcript" | "audio"

    @property
    def tp(self) -> int:
        return len(self.matches)

    @property
    def precision(self) -> float | None:
        return self.tp / self.predicted if self.predicted else None

    @property
    def recall(self) -> float | None:
        return self.tp / self.gold if self.gold else None

    @property
    def owner_accuracy(self) -> float | None:
        return sum(m.owner_ok for m in self.matches) / self.tp if self.tp else None

    @property
    def due_accuracy(self) -> float | None:
        return sum(m.due_ok for m in self.matches) / self.tp if self.tp else None

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "source": self.source,
            "gold": self.gold,
            "predicted": self.predicted,
            "true_positives": self.tp,
            "precision": self.precision,
            "recall": self.recall,
            "f1": f1(self.precision, self.recall),
            "owner_accuracy": self.owner_accuracy,
            "due_accuracy": self.due_accuracy,
            "wer": self.wer,
            "matches": [
                {
                    "gold": m.gold.model_dump(),
                    "pred": {"task": m.pred.task, "owner": m.pred.owner, "due": m.pred.due},
                    "score": round(m.score, 1),
                    "owner_ok": m.owner_ok,
                    "due_ok": m.due_ok,
                }
                for m in self.matches
            ],
            "missed": [g.model_dump() for g in self.missed],
            "extra": [{"task": p.task, "owner": p.owner, "due": p.due} for p in self.extra],
        }


def f1(p: float | None, r: float | None) -> float | None:
    if p is None or r is None:
        return None
    return 0.0 if p + r == 0 else 2 * p * r / (p + r)


def _same_field(gold: str | None, pred: str | None) -> bool:
    if gold is None or pred is None:
        return gold is None and pred is None
    g, p = normalize(gold), normalize(pred)
    # Turkish suffixes: "cuma" vs "cumaya", "gelecek toplantı" vs "gelecek toplantıda"
    return g == p or g.startswith(p) or p.startswith(g) or fuzz.ratio(g, p) >= 85


def task_similarity(a: str, b: str) -> float:
    """0-100. token_set_ratio tolerates extra words ("... ve gelecek toplantıda anlat")."""
    return float(fuzz.token_set_ratio(normalize(a), normalize(b)))


def match_items(
    gold: list[GoldItem], pred: list[ActionItem], threshold: float = DEFAULT_MATCH_THRESHOLD
) -> tuple[list[Match], list[GoldItem], list[ActionItem]]:
    """Greedy one-to-one matching by descending task similarity (>= threshold)."""
    pairs = sorted(
        (
            (task_similarity(g.task, p.task), gi, pi)
            for gi, g in enumerate(gold)
            for pi, p in enumerate(pred)
        ),
        reverse=True,
    )
    used_g: set[int] = set()
    used_p: set[int] = set()
    matches: list[Match] = []
    for score, gi, pi in pairs:
        if score < threshold:
            break
        if gi in used_g or pi in used_p:
            continue
        used_g.add(gi)
        used_p.add(pi)
        matches.append(Match(gold[gi], pred[pi], score))
    missed = [g for i, g in enumerate(gold) if i not in used_g]
    extra = [p for i, p in enumerate(pred) if i not in used_p]
    return matches, missed, extra


def score_case(
    name: str,
    gold: GoldFile,
    predicted: list[ActionItem],
    threshold: float = DEFAULT_MATCH_THRESHOLD,
) -> CaseResult:
    matches, missed, extra = match_items(gold.action_items, predicted, threshold)
    return CaseResult(
        name=name,
        gold=len(gold.action_items),
        predicted=len(predicted),
        matches=matches,
        missed=missed,
        extra=extra,
    )


def aggregate(results: list[CaseResult]) -> dict:
    """Micro-averaged totals over all cases."""
    tp = sum(r.tp for r in results)
    n_pred = sum(r.predicted for r in results)
    n_gold = sum(r.gold for r in results)
    p = tp / n_pred if n_pred else None
    r = tp / n_gold if n_gold else None
    owners = [m.owner_ok for res in results for m in res.matches]
    dues = [m.due_ok for res in results for m in res.matches]
    wers = [res.wer for res in results if res.wer is not None]
    return {
        "cases": len(results),
        "gold": n_gold,
        "predicted": n_pred,
        "true_positives": tp,
        "precision": p,
        "recall": r,
        "f1": f1(p, r),
        "owner_accuracy": sum(owners) / len(owners) if owners else None,
        "due_accuracy": sum(dues) / len(dues) if dues else None,
        "mean_wer": sum(wers) / len(wers) if wers else None,
    }


def find_cases(root: Path) -> list[Path]:
    """A case is any directory (at any depth) containing gold.json."""
    if (root / "gold.json").is_file():
        return [root]
    return sorted(p.parent for p in root.rglob("gold.json"))


def load_case(case_dir: Path) -> tuple[GoldFile, CaseConfig, Transcript | None]:
    gold = GoldFile.model_validate_json((case_dir / "gold.json").read_text(encoding="utf-8"))
    cfg_path = case_dir / "case.json"
    cfg = (
        CaseConfig.model_validate_json(cfg_path.read_text(encoding="utf-8"))
        if cfg_path.is_file()
        else CaseConfig()
    )
    ref_path = case_dir / "transcript.txt"
    ref_text = ref_path.read_text(encoding="utf-8") if ref_path.is_file() else None
    ref = Transcript.from_text(ref_text, language=cfg.language) if ref_text else None
    return gold, cfg, ref


def plain_text(transcript: Transcript) -> str:
    return " ".join(s.text for s in transcript.segments)


def save_report(path: Path, results: list[CaseResult], settings_info: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "settings": settings_info,
        "total": aggregate(results),
        "cases": [r.to_dict() for r in results],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
