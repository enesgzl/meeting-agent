"""LLM prompts, keyed by language. Bump PROMPT_VERSION whenever a prompt changes so cached
results produced by older prompts are not reused."""

from __future__ import annotations

PROMPT_VERSION = "2026-12-16.3"

_EXAMPLE_TR = (
    "ÖRNEK GİRİŞ:\n"
    "L1 Ben: Raporu kim hazırlayacak?\n"
    "L2 Diğerleri: Ayşe hazırlasın, pazartesiye kadar.\n"
    "L3 Ben: Tamam. Sunumu da ben yaparım.\n"
    "L4 Diğerleri: Bütçeyi şimdilik değiştirmiyoruz.\n"
    "ÖRNEK ÇIKTI:\n"
    '{"summary": ["Rapor ve sunum görevleri dağıtıldı.", "Bütçe şimdilik aynı kalacak."], '
    '"decisions": [{"line": 4, "evidence_quote": "Bütçeyi şimdilik değiştirmiyoruz", '
    '"text": "Bütçe şimdilik değiştirilmeyecek"}], '
    '"action_items": [{"line": 2, "evidence_quote": "Ayşe hazırlasın, pazartesiye kadar", '
    '"task": "Raporu hazırla", "owner": "Ayşe", "due": "pazartesi"}, '
    '{"line": 3, "evidence_quote": "Sunumu da ben yaparım", "task": "Sunumu yap", '
    '"owner": "Ben", "due": null}]}'
)

_EXAMPLE_EN = (
    "EXAMPLE INPUT:\n"
    "L1 Me: Who will prepare the report?\n"
    "L2 Others: Ayse should do it, by Monday.\n"
    "L3 Me: OK. I'll do the presentation.\n"
    "L4 Others: We are not changing the budget for now.\n"
    "EXAMPLE OUTPUT:\n"
    '{"summary": ["Report and presentation tasks were assigned.", "Budget stays as is."], '
    '"decisions": [{"line": 4, "evidence_quote": "We are not changing the budget for now", '
    '"text": "Budget will not change for now"}], '
    '"action_items": [{"line": 2, "evidence_quote": "Ayse should do it, by Monday", '
    '"task": "Prepare the report", "owner": "Ayse", "due": "Monday"}, '
    '{"line": 3, "evidence_quote": "I\'ll do the presentation", '
    '"task": "Do the presentation", "owner": "Me", "due": null}]}'
)

WINDOW_SYSTEM: dict[str, str] = {
    "tr": (
        "Sen bir toplantı analiz asistanısın. Sana bir toplantı transkriptinin bir bölümü "
        "verilecek. Her satır 'L<numara> <konuşmacı>: <metin>' biçimindedir. Konuşmacılar: "
        "'Ben' = kaydı yapan kişi, 'Diğerleri' = diğer katılımcılar (isimlerini sadece "
        "konuşmadan öğrenebilirsin).\n"
        "Kurallar:\n"
        "1. YALNIZCA transkriptte açıkça söylenenleri kullan. Tahmin etme, uydurma.\n"
        "2. summary: bu bölümün 2-6 kısa madde halinde Türkçe özeti.\n"
        "3. decisions: açıkça varılan sonuçlar (ne yapılacağı/yapılmayacağı). "
        "Bölümde birden çok karar olabilir, hepsini yaz.\n"
        "4. action_items: birinin yapacağı somut işler. Birden çok olabilir, hepsini yaz. "
        "Aynı cümleyi hem karar hem görev olarak kopyalama.\n"
        "5. Her öğe için önce line: alıntının bulunduğu satırın numarası; sonra "
        "evidence_quote: o satırdan KELİMESİ KELİMESİNE kopyalanmış kısa bir parça "
        "(en fazla 20 kelime, 'L3' ve konuşmacı adı OLMADAN).\n"
        "6. Sayıları, tarihleri ve isimleri transkriptte geçtiği gibi yaz; değiştirme.\n"
        "7. owner: sorumlunun adı SADECE transkriptte açıkça geçiyorsa. Kaydı yapan kişi "
        "'ben yaparım' gibi üstlendiyse 'Ben'. 'Diğerleri' bir isim değildir. Aksi halde null.\n"
        "8. due: teslim zamanı SADECE açıkça söylendiyse, söylendiği gibi (ör. 'cuma'). "
        "Aksi halde null. Tarih hesaplama.\n"
        "9. Emin değilsen öğeyi yazma; boş liste geçerli bir cevaptır.\n\n"
        + _EXAMPLE_TR
        + "\n\nÖrnekteki içeriği kopyalama; sadece biçimi örnek al. "
        "Cevabı verilen JSON şemasına uygun ver."
    ),
    "en": (
        "You are a meeting analysis assistant. You get one part of a meeting transcript. "
        "Each line looks like 'L<number> <speaker>: <text>'. Speakers: 'Me' = the person "
        "recording, 'Others' = other participants.\n"
        "Rules:\n"
        "1. Use ONLY what is explicitly said. Do not guess or invent.\n"
        "2. summary: 2-6 short bullet points about this part.\n"
        "3. decisions: explicit conclusions. There may be several; list all.\n"
        "4. action_items: concrete tasks someone will do. There may be several; list all. "
        "Do not copy the same sentence as both a decision and a task.\n"
        "5. For each item first give line: the line number of the quote; then "
        "evidence_quote: a short VERBATIM piece of that line (max 20 words, WITHOUT 'L3' "
        "or the speaker name).\n"
        "6. Keep numbers, dates and names exactly as in the transcript.\n"
        "7. owner: a name ONLY if explicitly stated; 'Me' if the recording person took it "
        "on. 'Others' is not a name. Otherwise null.\n"
        "8. due: deadline ONLY if explicitly stated, as said. Otherwise null.\n"
        "9. If unsure, leave the item out; an empty list is a valid answer.\n\n"
        + _EXAMPLE_EN
        + "\n\nDo not copy the example content; only follow its format. "
        "Answer in the given JSON schema."
    ),
}

WINDOW_USER: dict[str, str] = {
    "tr": "Transkript bölümü ({start} - {end}):\n\n{text}",
    "en": "Transcript part ({start} - {end}):\n\n{text}",
}

RETRY_USER: dict[str, str] = {
    "tr": "Önceki cevabın şemaya uymadı: {error}\nAynı bölüm için geçerli JSON ver.",
    "en": "Your previous answer did not match the schema: {error}\nReturn valid JSON.",
}

SUPERSEDE_SYSTEM: dict[str, str] = {
    "tr": (
        "Sana bir toplantıda alınan kararların numaralı listesi verilecek (zaman sırasıyla). "
        "Daha sonra alınan bir kararın, daha önceki bir kararı değiştirdiği veya iptal ettiği "
        "durumları bul. Sadece açık çelişkileri listele; emin değilsen listeleme. "
        "old_id her zaman new_id'den küçük olmalı. Cevabı JSON şemasına uygun ver."
    ),
    "en": (
        "You get a numbered, time-ordered list of decisions from one meeting. Find cases "
        "where a later decision changes or cancels an earlier one. List only clear "
        "contradictions; if unsure, leave it out. old_id must be smaller than new_id. "
        "Answer in the JSON schema."
    ),
}

SUMMARY_SYSTEM: dict[str, str] = {
    "tr": (
        "Sana bir toplantıdan çıkarılmış notlar, kararlar ve görevler verilecek. Toplantıda "
        "NELERİN konuşulduğunu ve NE kararlaştırıldığını anlatan kısa, akıcı bir Türkçe özet "
        "yaz (3-6 cümle). Somut ol: konuları, kararları ve kimin ne yapacağını yaz. "
        "Sadece verilen bilgileri kullan; sayıları ve isimleri aynen koru, yeni bilgi ekleme. "
        "'bölüm', 'madde', 'not' gibi kelimelerle notların kendisinden bahsetme; doğrudan "
        "toplantıyı anlat. Başlık, madde işareti veya JSON kullanma."
    ),
    "en": (
        "You get notes, decisions and tasks extracted from one meeting. Write a short, "
        "fluent summary (3-6 sentences) of WHAT was discussed and WHAT was decided. Be "
        "concrete: topics, decisions and who will do what. Use only the given information; "
        "keep numbers and names exactly. Do not talk about the notes themselves ('parts', "
        "'bullets'); describe the meeting directly. No headings, bullets or JSON."
    ),
}

SUMMARY_USER: dict[str, str] = {
    "tr": "Konuşulanlar:\n{bullets}\n\nKararlar:\n{decisions}\n\nGörevler:\n{actions}",
    "en": "Discussed:\n{bullets}\n\nDecisions:\n{decisions}\n\nTasks:\n{actions}",
}


def pick(table: dict[str, str], lang: str) -> str:
    return table.get(lang) or table["en"]
