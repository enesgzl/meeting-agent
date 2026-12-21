import type { Lang, Texts } from "./i18n";
import type { Line, MeetingRow, Task } from "./api";

/** 99 → "1:39", 3725 → "1:02:05" */
export function clock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const pad = (n: number) => String(n).padStart(2, "0");
  const h = Math.floor(s / 3600);
  const m = Math.floor(s / 60) % 60;
  return h ? `${h}:${pad(m)}:${pad(s % 60)}` : `${m}:${pad(s % 60)}`;
}

/** Local calendar day as YYYY-MM-DD. toISOString() would give the UTC day. */
export function isoDay(d = new Date()): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function dayText(day: string, lang: Lang, year = false): string {
  return new Date(`${day.slice(0, 10)}T00:00`).toLocaleDateString(lang, {
    day: "numeric",
    month: "long",
    year: year ? "numeric" : undefined,
  });
}

export function whenText(m: Pick<MeetingRow, "when" | "has_time">, lang: Lang): string {
  const day = dayText(m.when, lang, true);
  return m.has_time ? `${day} ${m.when.slice(11, 16)}` : day;
}

/** Heading for a group of meetings: "Aralık 2026" */
export function monthText(day: string, lang: Lang): string {
  return new Date(`${day.slice(0, 10)}T00:00`).toLocaleDateString(lang, { month: "long", year: "numeric" });
}

export function weekdayText(day: string, lang: Lang): string {
  return new Date(`${day.slice(0, 10)}T00:00`).toLocaleDateString(lang, { weekday: "short" });
}

/** "Ayşe Nur Kaya" → "AK" */
export function initials(name: string): string {
  const words = name.trim().split(/\s+/);
  const picked = words.length > 1 ? [words[0]!, words.at(-1)!] : words;
  return picked.map((x) => x.charAt(0).toLocaleUpperCase("tr")).join("");
}

export function daysLeft(due: string, today = isoDay()): number {
  return Math.round((Date.parse(due) - Date.parse(today)) / 86_400_000);
}

export function dueText(due: string, t: Texts, lang: Lang): string {
  const n = daysLeft(due);
  if (n < 0) return t.due.late(-n);
  if (n === 0) return t.due.today;
  if (n === 1) return t.due.tomorrow;
  return n <= 7 ? t.due.days(n) : dayText(due, lang);
}

/** Case-insensitive the Turkish way: İ/i and I/ı are pairs. */
export const fold = (text: string) => text.toLocaleLowerCase("tr");

export function matches(query: string, ...fields: (string | null | undefined)[]): boolean {
  const q = fold(query.trim()).replace(/^#/, "");
  return !q || fields.some((f) => f && fold(f).includes(q));
}

/** Index of the line being spoken at `time`, or the last one before it; -1 before the first. */
export function lineAt(lines: Pick<Line, "start">[], time: number): number {
  let low = 0;
  let high = lines.length;
  while (low < high) {
    const mid = (low + high) >> 1;
    if (lines[mid]!.start <= time + 0.05) low = mid + 1;
    else high = mid;
  }
  return low - 1;
}

/** Splits text around the matches of `query`, for highlighting. */
export function split(text: string, query: string): { text: string; hit: boolean }[] {
  const q = fold(query.trim());
  const low = fold(text);
  if (!q || low.length !== text.length) return [{ text, hit: false }];
  const parts = [];
  let at = 0;
  for (let i = low.indexOf(q); i >= 0; i = low.indexOf(q, at)) {
    if (i > at) parts.push({ text: text.slice(at, i), hit: false });
    parts.push({ text: text.slice(i, i + q.length), hit: true });
    at = i + q.length;
  }
  if (at < text.length) parts.push({ text: text.slice(at), hit: false });
  return parts;
}

/** Bars from the centre line: up for the first lane, down for the second. */
export function lanePath(bars: number[], height: number, direction: 1 | -1, gap = 0.3): string {
  const width = 1 - gap;
  return bars
    .map((v, i) => {
      const h = Math.max(0.6, v * height) * -direction;
      return `M${(i + gap / 2).toFixed(2)} 0h${width.toFixed(2)}v${h.toFixed(2)}h-${width.toFixed(2)}z`;
    })
    .join("");
}

/** Fewer bars for a narrow space; keeps the loudest of each group. */
export function squeeze(bars: number[], count: number): number[] {
  if (bars.length <= count) return bars;
  return Array.from({ length: count }, (_, i) =>
    Math.max(...bars.slice(Math.floor((i * bars.length) / count), Math.floor(((i + 1) * bars.length) / count))),
  );
}

export const byDue = (a: Task, b: Task) => (a.due_date ?? "9999").localeCompare(b.due_date ?? "9999");
