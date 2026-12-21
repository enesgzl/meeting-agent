import { useQuery } from "@tanstack/react-query";
import { CalendarPlus, Circle, CircleCheck, CircleDotDashed, ListChecks, Search } from "lucide-react";
import { useState } from "react";
import { api, type TaskStatus } from "../api";
import { AddTask, STATUSES, TaskCard, useTaskActions } from "../components/TaskCard";
import { Empty, Page } from "../components/ui";
import { useT } from "../i18n";
import { byDue, matches } from "../lib";

const ICONS = { open: Circle, doing: CircleDotDashed, done: CircleCheck };

export function TasksPage() {
  const t = useT();
  const { edit } = useTaskActions();
  const tasks = useQuery({ queryKey: ["tasks"], queryFn: api.tasks });
  const [query, setQuery] = useState("");
  const [person, setPerson] = useState("");
  const [over, setOver] = useState<TaskStatus | null>(null);
  const all = tasks.data ?? [];
  const people = [...new Set(all.flatMap((x) => x.person ?? []))].sort((a, b) => a.localeCompare(b, "tr"));
  const shown = all
    .filter((x) => (!person || x.person === person) && matches(query, x.task, x.person, x.meeting))
    .sort(byDue);

  return (
    <Page
      title={t.tasks.title}
      lead={t.tasks.lead}
      action={
        all.some((x) => x.due_date && x.status !== "done") && (
          <a href="/api/tasks.ics" download className="btn-plain">
            <CalendarPlus size={18} /> {t.tasks.calendar}
          </a>
        )
      }
    >
      <div className="panel p-3">
        <AddTask />
      </div>
      {all.length === 0 ? (
        <div className="mt-6">
          {tasks.isPending ? <p className="text-muted">{t.loading}</p> : <Empty icon={ListChecks} text={t.tasks.empty} />}
        </div>
      ) : (
        <>
          <div className="mt-4 mb-5 flex flex-wrap gap-3">
            <label className="relative block w-full max-w-xs">
              <Search size={18} className="absolute top-1/2 left-3 -translate-y-1/2 text-muted" />
              <input
                type="search"
                className="field pl-10"
                placeholder={t.tasks.search}
                aria-label={t.tasks.search}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </label>
            <select className="field w-auto" aria-label={t.tasks.person} value={person} onChange={(e) => setPerson(e.target.value)}>
              <option value="">{t.tasks.everyone}</option>
              {people.map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </div>
          <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-3">
            {STATUSES.map((status) => {
              const Icon = ICONS[status];
              const column = shown.filter((x) => x.status === status);
              return (
                <section
                  key={status}
                  aria-label={t.tasks.status[status]}
                  onDragOver={(e) => {
                    e.preventDefault();
                    setOver(status);
                  }}
                  onDragLeave={(e) => !e.currentTarget.contains(e.relatedTarget as Node) && setOver(null)}
                  onDrop={(e) => {
                    e.preventDefault();
                    setOver(null);
                    const id = Number(e.dataTransfer.getData("text/plain"));
                    if (all.some((x) => x.id === id && x.status !== status)) edit({ id, status });
                  }}
                  className={`rounded-xl border p-3 transition-colors ${over === status ? "border-other bg-other-soft" : "border-line bg-[#e8eef0]"}`}
                >
                  <h2 className="flex items-center gap-2 px-1.5 pt-0.5 pb-3">
                    <Icon size={18} className={status === "open" ? "text-muted" : "text-other"} />
                    {t.tasks.status[status]}
                    <span className="num ml-auto rounded-full bg-paper px-2 text-sm font-medium text-muted">{column.length}</span>
                  </h2>
                  <div className="space-y-2.5">
                    {column.map((x) => (
                      <article
                        key={x.id}
                        draggable
                        onDragStart={(e) => {
                          // text selection inside a field is not a drag of the card
                          if ((e.target as HTMLElement).tagName !== "ARTICLE") return e.preventDefault();
                          e.dataTransfer.setData("text/plain", String(x.id));
                        }}
                        className="cursor-grab rounded-lg border border-line bg-paper p-4 shadow-panel transition-colors hover:border-muted/50 active:cursor-grabbing"
                      >
                        <TaskCard task={{ ...x, evidence: null }} showMeeting />
                      </article>
                    ))}
                    {column.length === 0 && <p className="px-1.5 py-4 text-muted">{t.tasks.emptyColumn}</p>}
                  </div>
                </section>
              );
            })}
          </div>
        </>
      )}
    </Page>
  );
}
