import { useQuery } from "@tanstack/react-query";
import { AudioLines, FileUp, ListChecks, Mic, NotebookText, TextSearch } from "lucide-react";
import { Link } from "react-router";
import { api, type Channel, type Status, type Waveform } from "../api";
import { Avatar } from "../components/TaskCard";
import { Bars, PIN, PinIcon } from "../components/Lanes";
import { MeetingLink, Notice, PanelHead, Voice } from "../components/ui";
import { useLang, useT } from "../i18n";
import { byDue, daysLeft, dueText } from "../lib";

/** Sample conversation: who speaks from when to when, as parts of the whole. */
const TURNS: [Channel, number, number][] = [
  ["mic", 0.03, 0.27],
  ["system", 0.32, 0.64],
  ["mic", 0.69, 0.96],
];

const DEMO: Waveform = (() => {
  const count = 130;
  const lane = (channel: Channel) =>
    Array.from({ length: count }, (_, i) => {
      const x = i / count;
      const turn = TURNS.find(([c, a, b]) => c === channel && x >= a && x <= b);
      if (!turn) return 0.02;
      const inside = Math.sin((Math.PI * (x - turn[1])) / (turn[2] - turn[1])) ** 0.4;
      return inside * (0.3 + 0.65 * Math.abs(Math.sin(i * 1.7) * Math.cos(i * 0.61)));
    });
  return { mic: lane("mic"), system: lane("system") };
})();

function Demo() {
  const t = useT();
  return (
    <figure className="px-6 pt-2 pb-8 sm:px-9 lg:py-9" aria-label={t.home.demo}>
      <div className="relative h-28" aria-hidden>
        <Bars lanes={DEMO} faded />
        <div className="demo-played absolute inset-0">
          <Bars lanes={DEMO} />
        </div>
        <div className="demo-head absolute inset-y-0 left-full w-0.5 bg-white" />
      </div>
      <div className="mt-5 grid gap-4 text-white/90 sm:grid-cols-3">
        {TURNS.map(([channel, start], i) => (
          <p key={i} className="demo-line" style={{ animationDelay: `${start * 5}s` }}>
            <Voice channel={channel} />
            <br />
            {t.home.demoLines[i]}
          </p>
        ))}
      </div>
      <p
        className="demo-line mt-6 flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-console-line pt-5"
        style={{ animationDelay: "4.6s" }}
      >
        <span className={`grid h-6 w-5 place-items-center rounded ${PIN.task}`}>
          <PinIcon kind="task" />
        </span>
        <strong>{t.home.demoTask}</strong>
        <span className="text-white/70">{t.home.demoMeta}</span>
      </p>
    </figure>
  );
}

const STEP_ICONS = [AudioLines, NotebookText, TextSearch, ListChecks];

export function HomePage({ status }: { status?: Status }) {
  const t = useT();
  const lang = useLang();
  const meetings = useQuery({ queryKey: ["meetings"], queryFn: api.meetings });
  const tasks = useQuery({ queryKey: ["tasks"], queryFn: api.tasks });
  const upcoming = (tasks.data ?? [])
    .filter((x) => x.status !== "done" && x.due_date)
    .sort(byDue)
    .slice(0, 5);

  const health = useQuery({ queryKey: ["health"], queryFn: api.health, refetchInterval: 20_000 }).data;
  const missing = status && health && [
    !health.ollama ? t.home.noOllama : !health.llm_ready && t.home.noLlm(status.llm_model),
    !health.whisper_ready && t.home.noWhisper(status.whisper_model),
  ].filter(Boolean);

  return (
    <div className="space-y-8">
      <section className="console grid overflow-hidden lg:grid-cols-[5fr_7fr]">
        <div className="flex flex-col justify-center px-6 pt-9 pb-7 sm:px-9 lg:py-9">
          <h1 className="text-[2.1rem] leading-[1.06] sm:text-[2.5rem]">{t.home.title}</h1>
          <p className="mt-3.5 max-w-[42ch] text-white/80">{t.home.lead}</p>
          <div className="mt-7 flex flex-wrap gap-3">
            <Link to="/record" className="btn-accent">
              <Mic size={19} /> {t.home.record}
            </Link>
            <Link to="/upload" className="btn border border-white/30 hover:bg-white/10">
              <FileUp size={19} /> {t.home.upload}
            </Link>
          </div>
        </div>
        <div className="flex flex-col justify-center">
          <Demo />
        </div>
      </section>

      {!!missing?.length && (
        <section>
          <h2 className="mb-3 text-lg">{t.home.notReady}</h2>
          <div className="space-y-2">
            {missing.map((x) => (
              <Notice key={String(x)}>{x}</Notice>
            ))}
          </div>
        </section>
      )}

      {!!meetings.data?.length && (
        <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,8fr)_minmax(0,5fr)]">
          <section className="panel overflow-hidden">
            <PanelHead title={t.home.recent}>
              <Link to="/meetings" className="link text-sm">
                {t.seeAll}
              </Link>
            </PanelHead>
            <div className="divide-y divide-line">
              {meetings.data.slice(0, 5).map((m) => (
                <MeetingLink key={m.id} meeting={m} />
              ))}
            </div>
          </section>
          <section className="panel overflow-hidden">
            <PanelHead title={t.home.upcoming}>
              <Link to="/tasks" className="link text-sm">
                {t.seeAll}
              </Link>
            </PanelHead>
            {upcoming.length ? (
              <ul className="divide-y divide-line">
                {upcoming.map((x) => (
                  <li key={x.id} className="flex items-center gap-3 px-5 py-3">
                    <Avatar name={x.person} />
                    <span className="min-w-0 flex-1">
                      <span className="block leading-snug font-medium">{x.task}</span>
                      {x.person && <span className="block text-sm text-muted">{x.person}</span>}
                    </span>
                    <span
                      className={`shrink-0 text-sm font-semibold ${daysLeft(x.due_date!) < 0 ? "text-brick" : "text-muted"}`}
                    >
                      {dueText(x.due_date!, t, lang)}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="px-5 py-6 text-muted">{t.home.noUpcoming}</p>
            )}
          </section>
        </div>
      )}

      <section className="panel">
        <PanelHead title={t.home.how} />
        <ol className="grid gap-x-8 gap-y-7 px-5 py-6 sm:grid-cols-2 xl:grid-cols-4">
          {t.home.steps.map(([title, text], i) => {
            const Icon = STEP_ICONS[i]!;
            return (
              <li key={title}>
                <Icon size={24} strokeWidth={1.7} className="text-other" />
                <h3 className="mt-3">
                  {i + 1}. {title}
                </h3>
                <p className="mt-1 text-sm text-muted">{text}</p>
              </li>
            );
          })}
        </ol>
      </section>
    </div>
  );
}
