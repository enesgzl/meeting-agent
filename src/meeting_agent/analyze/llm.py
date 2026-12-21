"""Minimal Ollama client (localhost only) with streaming, structured output and a call budget.

Every request sets ``num_ctx``, ``num_predict``, ``temperature`` and ``keep_alive``
explicitly. Each call is logged with Ollama's own measured counters (prompt/eval tokens and
durations) so we can detect context overflow instead of silently truncating.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from meeting_agent.config import LLMSettings
from meeting_agent.logging_utils import get_logger

log = get_logger("llm")

TokenFn = Callable[[str], None]


class LLMError(RuntimeError):
    pass


class LLMBudgetExceeded(LLMError):
    pass


@dataclass
class LLMCallStats:
    label: str
    wall_seconds: float
    prompt_tokens: int | None = None
    output_tokens: int | None = None
    load_seconds: float | None = None
    prompt_eval_seconds: float | None = None
    eval_seconds: float | None = None
    context_full: bool = False


@dataclass
class LLMResponse:
    text: str
    stats: LLMCallStats


class LLMClient(Protocol):
    calls: list[LLMCallStats]

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        schema: dict[str, Any] | None = None,
        on_token: TokenFn | None = None,
        label: str = "",
    ) -> LLMResponse: ...


def _ns_to_s(v: Any) -> float | None:
    return round(v / 1e9, 3) if isinstance(v, int | float) else None


@dataclass
class OllamaClient:
    settings: LLMSettings
    calls: list[LLMCallStats] = field(default_factory=list)
    transport: httpx.BaseTransport | None = None  # injectable for tests

    def _client(self) -> httpx.Client:
        return httpx.Client(
            base_url=self.settings.base_url,
            timeout=httpx.Timeout(self.settings.request_timeout_s, connect=5.0),
            transport=self.transport,
        )

    def options(self) -> dict[str, Any]:
        s = self.settings
        opts: dict[str, Any] = {
            "num_ctx": s.num_ctx,
            "num_predict": s.num_predict,
            "temperature": s.temperature,
        }
        if s.seed is not None:
            opts["seed"] = s.seed
        return opts

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        schema: dict[str, Any] | None = None,
        on_token: TokenFn | None = None,
        label: str = "",
    ) -> LLMResponse:
        parts: list[str] = []
        for piece in self.stream(messages, schema=schema, label=label):
            parts.append(piece)
            if on_token:
                on_token(piece)
        return LLMResponse("".join(parts), self.calls[-1])

    def stream(
        self,
        messages: list[dict[str, str]],
        *,
        schema: dict[str, Any] | None = None,
        label: str = "",
    ) -> Iterator[str]:
        """Yield the answer piece by piece; the call is logged once it is complete."""
        if len(self.calls) >= self.settings.max_calls_per_run:
            raise LLMBudgetExceeded(
                f"LLM call budget exhausted ({self.settings.max_calls_per_run} calls)"
            )
        body: dict[str, Any] = {
            "model": self.settings.model,
            "messages": messages,
            "stream": True,
            "keep_alive": self.settings.keep_alive,
            "options": self.options(),
        }
        if schema is not None:
            body["format"] = schema
        final: dict[str, Any] = {}
        t0 = time.perf_counter()
        try:
            with self._client() as client, client.stream("POST", "/api/chat", json=body) as r:
                if r.status_code != 200:
                    r.read()
                    raise LLMError(f"Ollama HTTP {r.status_code}: {r.text[:300]}")
                for line in r.iter_lines():
                    if not line:
                        continue
                    chunk = json.loads(line)
                    if "error" in chunk:
                        raise LLMError(f"Ollama error: {chunk['error']}")
                    piece = chunk.get("message", {}).get("content", "")
                    if piece:
                        yield piece
                    if chunk.get("done"):
                        final = chunk
        except httpx.HTTPError as exc:
            raise LLMError(f"Ollama request failed: {exc}") from exc
        wall = time.perf_counter() - t0
        prompt_tokens = final.get("prompt_eval_count")
        stats = LLMCallStats(
            label=label,
            wall_seconds=round(wall, 3),
            prompt_tokens=prompt_tokens,
            output_tokens=final.get("eval_count"),
            load_seconds=_ns_to_s(final.get("load_duration")),
            prompt_eval_seconds=_ns_to_s(final.get("prompt_eval_duration")),
            eval_seconds=_ns_to_s(final.get("eval_duration")),
            context_full=bool(prompt_tokens and prompt_tokens >= self.settings.num_ctx - 16),
        )
        self.calls.append(stats)
        log.info(
            "llm call %s: %.2f s, prompt %s tok, output %s tok",
            label,
            wall,
            stats.prompt_tokens,
            stats.output_tokens,
            extra={"stage": "llm", "llm_call": stats.__dict__, "model": self.settings.model},
        )
        if stats.context_full:
            log.warning(
                "prompt filled the context window (%s tokens, num_ctx=%s): input may be "
                "truncated; lower analysis.window_minutes or raise llm.num_ctx",
                prompt_tokens,
                self.settings.num_ctx,
            )

    def ping(self) -> bool:
        try:
            with self._client() as client:
                return client.get("/api/version", timeout=3).status_code == 200
        except httpx.HTTPError:
            return False

    def loaded_models(self) -> list[str]:
        try:
            with self._client() as client:
                data = client.get("/api/ps", timeout=3).json()
        except (httpx.HTTPError, ValueError):
            return []
        return [m.get("name", "") for m in data.get("models", [])]

    def unload(self) -> None:
        """Ask Ollama to free the model now (keep_alive=0)."""
        try:
            with self._client() as client:
                client.post("/api/generate", json={"model": self.settings.model, "keep_alive": 0})
        except httpx.HTTPError as exc:
            log.warning("could not unload ollama model: %s", exc)
