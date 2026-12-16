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


# Negation in Turkish is mostly a verb suffix: "almıyoruz", "yapmayacağız", "vermeyelim",
# "gelmez", "olmadı"; plus the words "değil", "yok". English: not / n't / no / never.
# Only used to detect a quote/text polarity flip, so a rare false positive is harmless.
_NEGATION = re.compile(
    # -mıyor | -mayacak/-mayalım/-mayın/-mayız | -maz | -madı | -masın (and e-variants);
    # not "-mayı/-maya", which are case endings of verbal nouns ("güncellemeyi").
    r"m[ıiuü]yor|ma(?:ya[cl]|y[ıi]n|y[ıi]z|z\b|d[ıi]|s[ıi]n\b)"
    r"|me(?:ye[cl]|yin|yiz|z\b|di|sin\b)|\bdeğil|\byok\b|\bhayır\b"
    r"|\bnot\b|\w+n t\b|\bno\b|\bnever\b"  # normalize() turns "don't" into "don t"
)


def is_negative(text: str) -> bool:
    return bool(_NEGATION.search(normalize(text)))


# "pazar" alone is left out: it would match "pazarlama"; "pazar günü" is covered.
_DAYS_TR = r"pazartesi|salı|çarşamba|perşembe|cumartesi|cuma|pazar\s+gün"
# k → ğ before a vowel suffix: "aralığa", "ocağın"
_MONTHS_TR = r"oca[kğ]|şubat|mart|nisan|mayıs|haziran|temmuz|ağustos|eylül|ekim|kasım|aralı[kğ]"
_DUE_TR = re.compile(
    rf"\b(?:(?:\d{{1,2}}\s+)?(?:{_MONTHS_TR})|(?:{_DAYS_TR})|yarın|bugün|haftaya|"
    # not "bu ay/bu hafta": "Bu ay maliyetler arttı" describes the past, not a deadline
    r"(?:gelecek|önümüzdeki)\s+(?:hafta|ay|cuma|pazartesi)|ay\s+sonu|hafta\s+sonu)"
    r"[\w'’]*"
    r"(?:\s+(?:sabah|öğle|öğlen|akşam|gün)[\w'’]*)?"
    r"(?:\s+(?:kadar|dek|içinde))?",
    re.IGNORECASE,
)
_DUE_EN = re.compile(
    r"\b(?:by|before|until|on|next)\s+(?:(?:monday|tuesday|wednesday|thursday|friday|"
    r"saturday|sunday|tomorrow|today|week|month|the\s+end\s+of\s+\w+)|"
    r"(?:january|february|march|april|may|june|july|august|september|october|november|"
    r"december)(?:\s+\d{1,2})?)\b|\b(?:tomorrow|today)\b",
    re.IGNORECASE,
)


def find_due(text: str, lang: str) -> str | None:
    """A deadline phrase stated in ``text`` itself, as spoken ("28 Aralığa kadar")."""
    pattern = _DUE_TR if lang == "tr" else _DUE_EN
    m = pattern.search(text.replace("İ", "i").replace("I", "ı") if lang == "tr" else text)
    if not m:
        return None
    return text[m.start() : m.end()].strip(" ,.;:")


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
