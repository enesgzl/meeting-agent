import { useQuery } from "@tanstack/react-query";
import { FileUp, Library, Mic, Search } from "lucide-react";
import { Link, useSearchParams } from "react-router";
import { api, type MeetingRow } from "../api";
import { Empty, MeetingLink, Page } from "../components/ui";
import { useLang, useT } from "../i18n";
import { matches, monthText } from "../lib";

/** The filter lives in the address, so "back" from a meeting returns to the same list. */
export function MeetingsPage() {
  const t = useT();
  const lang = useLang();
  const [params, setParams] = useSearchParams();
  const meetings = useQuery({ queryKey: ["meetings"], queryFn: api.meetings });
  const query = params.get("q") ?? "";
  const picked = params.getAll("tag");
  const all = meetings.data ?? [];

  const counts = new Map<string, number>();
  for (const tag of all.flatMap((m) => m.tags)) counts.set(tag, (counts.get(tag) ?? 0) + 1);
  const tags = [...counts].sort((a, b) => b[1] - a[1]).slice(0, 20);
  const shown = all.filter(
    (m) => picked.every((x) => m.tags.includes(x)) && matches(query, m.title, ...m.tags),
  );

  const months = new Map<string, MeetingRow[]>(); // the server sorts them, newest first
  for (const m of shown) {
    const month = monthText(m.when, lang);
    months.set(month, [...(months.get(month) ?? []), m]);
  }

  const update = (q: string, chosen: string[]) => {
    const next = new URLSearchParams(q ? { q } : {});
    chosen.forEach((x) => next.append("tag", x));
    setParams(next, { replace: true });
  };

  return (
    <Page title={t.meetings.title} lead={t.meetings.lead}>
      {all.length > 0 && (
        <div className="mb-6 space-y-3">
          <label className="relative block max-w-xl">
            <Search size={18} className="absolute top-1/2 left-3 -translate-y-1/2 text-muted" />
            <input
              type="search"
              className="field pl-10"
              placeholder={t.meetings.search}
              aria-label={t.meetings.search}
              value={query}
              onChange={(e) => update(e.target.value, picked)}
            />
          </label>
          {tags.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {tags.map(([tag, n]) => {
                const on = picked.includes(tag);
                return (
                  <button
                    key={tag}
                    type="button"
                    aria-pressed={on}
                    onClick={() => update(query, on ? picked.filter((x) => x !== tag) : [...picked, tag])}
                    className={`rounded-lg border px-2.5 py-1 text-sm font-medium transition-colors ${on ? "border-other-ink bg-other-ink text-white" : "border-line bg-paper text-ink hover:bg-fog"}`}
                  >
                    #{tag} <span className="num opacity-70">{n}</span>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      )}
      {shown.length > 0 ? (
        <div className="space-y-7">
          {[...months].map(([month, rows]) => (
            <section key={month}>
              <h2 className="mb-2.5 text-muted">{month}</h2>
              <div className="panel divide-y divide-line overflow-hidden">
                {rows.map((m) => (
                  <MeetingLink key={m.id} meeting={m} dayOnly />
                ))}
              </div>
            </section>
          ))}
        </div>
      ) : meetings.isPending || all.length ? (
        <p className="text-muted">{meetings.isPending ? t.loading : t.meetings.noMatch}</p>
      ) : (
        <Empty icon={Library} text={t.meetings.empty}>
          <Link to="/record" className="btn-main">
            <Mic size={18} /> {t.home.record}
          </Link>
          <Link to="/upload" className="btn-plain">
            <FileUp size={18} /> {t.home.upload}
          </Link>
        </Empty>
      )}
    </Page>
  );
}
