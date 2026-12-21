"""Scripted stand-in for the Ollama client. Returns items only when their evidence quote is
present in the window it is shown (like a well-behaved model), plus deliberate
hallucinations that grounding must reject."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

from meeting_agent.analyze.llm import LLMCallStats, LLMResponse

DECISIONS = [
    {
        "text": "Ödeme servisinde zaman aşımı 15 saniyeye çıkarılacak",
        "evidence_quote": "zaman aşımını on beş saniyeye çıkarıyoruz",
        "timestamp": "00:01:40",
    },
    {
        "text": "Mobil yayın salı günü yapılacak",
        "evidence_quote": "mobil yayın salı günü yapılacak",
        "timestamp": "00:06:45",
    },
    {
        "text": "E-posta sağlayıcısı değişikliğine şimdilik karar verilmedi",
        "evidence_quote": "sağlayıcı değişikliğine şimdi karar vermeyelim",
        "timestamp": "00:10:40",
    },
    {
        "text": "Mobil yayın çarşambaya alındı",
        "evidence_quote": "yayını salı değil çarşamba yapmaya karar verdik",
        "timestamp": "00:14:50",
    },
]

ACTIONS = [
    {
        "task": "Ödeme servisinde zaman aşımını 15 saniyeye çıkar",
        "owner": "Burak",
        "due": "perşembe",
        "evidence_quote": "Burak burada, ben hallederim, perşembeye kadar biter",
        "timestamp": "00:02:20",
    },
    {
        "task": "Ödeme servisinde zaman aşımını 15 saniyeye çıkar",
        "owner": "Selin",
        "due": "cuma",
        "evidence_quote": "Zaman aşımı değişikliğini Burak yerine Selin yapacak",
        "timestamp": "00:13:20",
    },
    {
        "task": "Kalan iki ekranın testlerini bitir",
        "owner": "Elif",
        "due": "cuma",
        "evidence_quote": "Kalan ekranların testini Elif bitirecek, cumaya kadar",
        "timestamp": "00:07:10",
    },
    {
        "task": "Mağaza açıklamalarını güncelle",
        "owner": "Ben",
        "due": None,
        "evidence_quote": "Mağaza açıklamalarını da ben güncellerim",
        "timestamp": "00:07:40",
    },
    {
        # owner invented by the model -> must become null
        "task": "Hata mesajı metinlerini sadeleştir",
        "owner": "Ahmet",
        "due": None,
        "evidence_quote": "Metinleri sadeleştirmek lazım",
        "timestamp": "00:03:20",
    },
    {
        # due invented by the model -> must become null; appears in two overlapping windows
        "task": "E-posta gecikmesini analiz edip gelecek toplantıda anlat",
        "owner": "Murat",
        "due": "15 Ocak",
        "evidence_quote": "Murat e-posta gecikmesini analiz etsin",
        "timestamp": "00:11:05",
    },
]

# Present in every window: quote does not exist in the transcript -> must be rejected.
HALLUCINATED_DECISION = {
    "text": "Bütçe yüzde on artırılacak",
    "evidence_quote": "bütçeyi yüzde on artırıyoruz",
    "timestamp": "00:04:00",
}


def _in(quote: str, text: str) -> bool:
    return quote.lower() in text.lower()


class ScriptedLLM:
    def __init__(
        self,
        *,
        bad_json_first: int = 0,
        supersede: Callable[[str], list[dict]] | None = None,
        summary: str = "Ekip ödeme, mobil yayın ve destek konularını konuştu.",
    ) -> None:
        self.calls: list[LLMCallStats] = []
        self.requests: list[dict[str, Any]] = []
        self.bad_json_left = bad_json_first
        self.supersede = supersede or self._default_supersede
        self.summary = summary
        self.title = {"title": "Ödeme ve mobil yayın planı", "tags": ["#Ödeme", "uzay", "mobil"]}

    @staticmethod
    def _default_supersede(listing: str) -> list[dict]:
        ids = {}
        for line in listing.splitlines():
            m = re.match(r"(\d+)\. ", line)
            if m and "salı günü" in line:
                ids["old"] = int(m.group(1))
            if m and "çarşamba" in line:
                ids["new"] = int(m.group(1))
        if len(ids) == 2:
            return [{"old_id": ids["old"], "new_id": ids["new"], "reason": "tarih değişti"}]
        return []

    def chat(self, messages, *, schema=None, on_token=None, label=""):
        self.requests.append({"label": label, "messages": messages, "schema": schema})
        self.calls.append(LLMCallStats(label=label, wall_seconds=0.0))
        user = messages[1]["content"]
        if label.startswith("window"):
            if self.bad_json_left > 0:
                self.bad_json_left -= 1
                text = '{"summary": "not a list"'
            else:
                text = json.dumps(
                    {
                        "summary": [f"Bölüm özeti ({label})"],
                        "decisions": [d for d in DECISIONS if _in(d["evidence_quote"], user)]
                        + [HALLUCINATED_DECISION],
                        "action_items": [a for a in ACTIONS if _in(a["evidence_quote"], user)],
                    },
                    ensure_ascii=False,
                )
        elif label == "supersede":
            text = json.dumps({"superseded": self.supersede(user)}, ensure_ascii=False)
        elif label == "title":
            text = json.dumps(self.title, ensure_ascii=False)
        elif label == "sections":
            keys = schema["properties"]
            text = json.dumps({k: v["enum"][i % 2] for i, (k, v) in enumerate(keys.items())})
        else:
            text = self.summary
        if on_token:
            for piece in text.split(" "):
                on_token(piece + " ")
        return LLMResponse(text, self.calls[-1])
