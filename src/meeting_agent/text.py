"""Text normalization shared by evidence matching, echo filtering and WER."""

from __future__ import annotations

import re

_PUNCT = re.compile(r"[^\w\s]")
_QUOTE_PREFIX = re.compile(
    r"""^\s*
    (?:L\d+\s*[:.)|-]?\s*)?                 # line marker "L12"
    (?:\[\s*\d{1,2}:\d{2}(?::\d{2})?\s*\]\s*)?  # timestamp "[00:01:40]"
    (?:L\d+\s*[:.)|-]?\s*)?
    (?:[^\s:"“”]{1,20}:\s+)?                # speaker label "Ben:"
    """,
    re.VERBOSE,
)

_UNITS = {
    "sıfır": 0, "bir": 1, "iki": 2, "üç": 3, "dört": 4, "beş": 5,
    "altı": 6, "yedi": 7, "sekiz": 8, "dokuz": 9,
}  # fmt: skip
_TENS = {
    "on": 10, "yirmi": 20, "otuz": 30, "kırk": 40, "elli": 50,
    "altmış": 60, "yetmiş": 70, "seksen": 80, "doksan": 90,
}  # fmt: skip


def normalize(text: str) -> str:
    """Turkish-aware lowercasing (I→ı, İ→i), punctuation stripped, whitespace collapsed."""
    text = text.replace("I", "ı").replace("İ", "i").lower()
    return " ".join(_PUNCT.sub(" ", text).split())


_STOPWORDS = {
    "olarak", "olacak", "yapılacak", "edilecek", "karar", "verildi", "şimdilik",
    "sonra", "önce", "bunu", "şunu", "için", "gibi", "kadar", "daha", "belirlendi",
    "bir", "iki", "olan", "yapalım", "edelim",
}  # fmt: skip


def stems(text: str, length: int = 5) -> set[str]:
    """Crude Turkish stemming: prefixes of content words ("yayın", "yayını" -> "yayın")."""
    return {w[:length] for w in normalize(text).split() if len(w) >= 4 and w not in _STOPWORDS}


def share_stem(a: str, b: str, length: int = 5) -> bool:
    return bool(stems(a, length) & stems(b, length))


def clean_quote(quote: str) -> str:
    """Remove line markers, timestamps and speaker labels a model copied into a quote."""
    q = _QUOTE_PREFIX.sub("", quote.strip(), count=1)
    return q.strip().strip("\"'“”‘’").strip()


def numbers_in(text: str) -> set[int]:
    """Numbers written as digits or as Turkish words ("on beş" → 15, "iki yüz on" → 210).

    Inflected word forms are handled by prefix ("beşte", "onda" count; "bin" alone is
    ambiguous with the verb stem and is only used inside a number run).
    """
    found: set[int] = set()
    total = current = 0
    in_run = False

    def flush() -> None:
        nonlocal total, current, in_run
        if in_run:
            found.add(total + current)
        total = current = 0
        in_run = False

    for word in normalize(text).split():
        if word.isdigit():
            flush()
            found.add(int(word))
            continue
        value = _word_value(word)
        if value is None:
            flush()
            continue
        kind, v = value
        if kind == "bin" and not in_run:
            continue  # "bin" alone: too ambiguous
        in_run = True
        if kind == "unit_or_ten":
            current += v
        elif kind == "yüz":
            current = (current or 1) * 100
        elif kind == "bin":
            total += (current or 1) * 1000
            current = 0
    flush()
    return found


def _word_value(word: str) -> tuple[str, int] | None:
    for table in (_TENS, _UNITS):
        if word in table:
            return ("unit_or_ten", table[word])
    if word == "yüz":
        return ("yüz", 100)
    if word == "bin":
        return ("bin", 1000)
    # inflected forms such as "beşte", "dokuza", "otuzda": exact stem + short suffix
    for table in (_TENS, _UNITS):
        for stem, v in table.items():
            if len(stem) >= 3 and word.startswith(stem) and len(word) - len(stem) <= 3:
                return ("unit_or_ten", v)
    return None
