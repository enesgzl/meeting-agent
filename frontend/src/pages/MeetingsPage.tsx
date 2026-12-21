import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { useSearchParams } from "react-router";
import { api } from "../api";
import { MeetingLink, Page } from "../components/ui";
import { useT } from "../i18n";
import { matches } from "../lib";

/** The filter lives in the address, so "back" from a meeting returns to the same list. */
export function MeetingsPage() {
  const t = useT();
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

  const update = (q: string, chosen: string[]) => {
    const next = new URLSearchParams(q ? { q } : {});
    chosen.forEach((x) => next.append("tag", x));
    setParams(next, { replace: true });
  };

  return (
    <Page title={t.meetings.title}>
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
                    className={`rounded-md px-2.5 py-1 font-medium transition-colors ${on ? "bg-other-ink text-white" : "bg-other-soft text-other-ink hover:bg-[#c9e8eb]"}`}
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
        <div className="divide-y divide-line overflow-hidden rounded-xl bg-paper">
          {shown.map((m) => (
            <MeetingLink key={m.id} meeting={m} />
          ))}
        </div>
      ) : (
        <p className="text-muted">
          {meetings.isPending ? t.loading : all.length ? t.meetings.noMatch : t.meetings.empty}
        </p>
      )}
    </Page>
  );
}
