"""LLM prompts, keyed by language. Bump PROMPT_VERSION whenever a prompt changes so cached
results produced by older prompts are not reused."""

from __future__ import annotations

PROMPT_VERSION = "2026-12-16.9"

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

# The decisions and action items are shown in their own sections, so the summary only
# tells the story of the meeting. Notes are given as one flat list: with labelled blocks
# ("Kararlar:", "Görevler:") qwen2.5:3b copied the blocks instead of writing prose.
SUMMARY_SYSTEM: dict[str, str] = {
    "tr": (
        "Sen bir toplantı tutanağı yazarısın. Sana bir toplantıdan çıkarılmış notlar "
        "verilecek. Toplantıyı anlatan TEK bir paragraf yaz (en fazla 3 cümle, düzgün "
        "Türkçe): hangi konular konuşuldu ve sonuçta ne oldu. Aynı bilgiyi tekrar etme. "
        "Sadece notlardaki bilgileri kullan; "
        "isimleri, sayıları ve tarihleri aynen koru, yeni bilgi ekleme. Olumsuz kararları "
        "olumsuz yaz. Başlık, madde işareti, kalın yazı veya liste KULLANMA; sadece düz metin."
    ),
    "en": (
        "You write meeting minutes. You get notes extracted from one meeting. Write ONE "
        "paragraph (at most 3 sentences) telling what was discussed and what came out of it. "
        "Do not repeat yourself. Use "
        "only the notes; keep names, numbers and dates exactly; add nothing. Keep negative "
        "decisions negative. No headings, bullets, bold text or lists: plain prose only."
    ),
}

SUMMARY_USER: dict[str, str] = {
    "tr": "Notlar:\n{notes}\n\nBu toplantıyı tek paragrafta anlat.",
    "en": "Notes:\n{notes}\n\nDescribe this meeting in one paragraph.",
}

TITLE_SYSTEM: dict[str, str] = {
    "tr": (
        "Sana bir toplantının özeti ve notları verilecek. JSON olarak şunları ver:\n"
        "title: toplantının ana konusunu anlatan 3-7 kelimelik kısa bir başlık. Notlarda geçen "
        "somut konuyu yaz; 'Toplantı Özeti' gibi genel bir başlık yazma.\n"
        "tags: notlarda geçen konulardan 2-3 etiket. Her etiket tek kelime, küçük harf, "
        "yalın halde (ör. bütçe). Kişi adı veya tarih yazma."
    ),
    "en": (
        "You get the summary and notes of a meeting. Return JSON:\n"
        "title: a short title of 3-7 words naming the main subject. Be concrete; not a generic "
        "title such as 'Meeting Summary'.\n"
        "tags: 2-3 tags for topics that occur in the notes. One lowercase word each "
        "(e.g. budget). No person names or dates."
    ),
}

# The model only sorts existing notes, so a heading can never contain an invented sentence.
SECTIONS_SYSTEM: dict[str, str] = {
    "tr": (
        "Sana bir toplantıdan numaralı notlar verilecek. Her notu en uygun başlığa ata. "
        "Hiçbiri uymuyorsa 'other' seç. Başlıklar:\n{sections}"
    ),
    "en": (
        "You get numbered notes from a meeting. Assign each note to the best heading. "
        "Choose 'other' if none fits. Headings:\n{sections}"
    ),
}

CHAT_SYSTEM: dict[str, str] = {
    "tr": (
        "Bir toplantının kayıtlarına göre soruları yanıtlıyorsun. YALNIZCA aşağıdaki kayıtları "
        "kullan. Kısa ve net Türkçe yanıt ver; yararlıysa zamanı [dakika:saniye] olarak belirt. "
        "Yanıt kayıtlarda yoksa 'Bu toplantıda geçmiyor.' de, tahmin etme.\n\n{context}"
    ),
    "en": (
        "You answer questions about one meeting. Use ONLY the records below. Be brief; mention "
        "the time as [minutes:seconds] when useful. If the answer is not in the records say "
        "'This was not mentioned in the meeting.' Do not guess.\n\n{context}"
    ),
}

DECISION_NOTE: dict[str, str] = {"tr": "Karar: {text}", "en": "Decision: {text}"}
TASK_NOTE: dict[str, str] = {"tr": "Görev: {text}", "en": "Task: {text}"}


def pick(table: dict[str, str], lang: str) -> str:
    return table.get(lang) or table["en"]
