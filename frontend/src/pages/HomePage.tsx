import { useQuery } from "@tanstack/react-query";
import { FileUp, Flag, Mic } from "lucide-react";
import { Link } from "react-router";
import { api, type Channel, type Status, type Waveform } from "../api";
import { Bars } from "../components/Lanes";
import { MeetingLink, Notice, Voice } from "../components/ui";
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
    <figure className="px-6 pt-8 pb-7 sm:px-10" aria-label={t.home.demo}>
      <div className="relative h-32" aria-hidden>
        <Bars lanes={DEMO} faded />
        <div className="demo-played absolute inset-0">
          <Bars lanes={DEMO} />
        </div>
        <div className="demo-head absolute inset-y-0 left-full w-0.5 bg-ink" />
      </div>
      <div className="mt-5 grid gap-4 sm:grid-cols-3">
        {TURNS.map(([channel, start], i) => (
          <p key={i} className="demo-line" style={{ animationDelay: `${start * 5}s` }}>
            <Voice channel={channel} />
            <br />
            {t.home.demoLines[i]}
          </p>
        ))}
      </div>
      <p
        className="demo-line mt-6 flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-line pt-5"
        style={{ animationDelay: "4.6s" }}
      >
        <span className="grid h-6 w-5 place-items-center rounded bg-petrol text-white">
          <Flag size={12} strokeWidth={2.5} />
        </span>
        <strong>{t.home.demoTask}</strong>
        <span className="text-muted">{t.home.demoMeta}</span>
      </p>
    </figure>
  );
}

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
    <div className="space-y-12">
      <section className="grid overflow-hidden rounded-2xl bg-paper lg:grid-cols-[5fr_7fr]">
        <div className="flex flex-col justify-center bg-petrol px-6 py-9 text-white sm:px-10 lg:py-12">
          <h1 className="text-4xl leading-[1.05] sm:text-[2.75rem]">{t.home.title}</h1>
          <p className="mt-4 max-w-[42ch] text-lg text-white/85">{t.home.lead}</p>
          <div className="mt-7 flex flex-wrap gap-3">
            <Link to="/record" className="btn bg-me text-petrol-deep hover:bg-[#f6ad27]">
              <Mic size={19} /> {t.home.record}
            </Link>
            <Link to="/upload" className="btn border border-white/40 hover:bg-white/10">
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
          <h2 className="mb-3 text-xl">{t.home.notReady}</h2>
          <div className="space-y-2">
            {missing.map((x) => (
              <Notice key={String(x)}>{x}</Notice>
            ))}
          </div>
        </section>
      )}

      {!!meetings.data?.length && (
        <div className="grid items-start gap-x-10 gap-y-10 lg:grid-cols-[3fr_2fr]">
          <section>
            <div className="mb-3 flex items-baseline justify-between">
              <h2 className="text-xl">{t.home.recent}</h2>
              <Link to="/meetings" className="link">
                {t.seeAll}
              </Link>
            </div>
            <div className="divide-y divide-line overflow-hidden rounded-xl bg-paper">
              {meetings.data.slice(0, 4).map((m) => (
                <MeetingLink key={m.id} meeting={m} />
              ))}
            </div>
          </section>
          <section>
            <div className="mb-3 flex items-baseline justify-between">
              <h2 className="text-xl">{t.home.upcoming}</h2>
              <Link to="/tasks" className="link">
                {t.seeAll}
              </Link>
            </div>
            {upcoming.length ? (
              <ul className="divide-y divide-line border-y border-line">
                {upcoming.map((x) => (
                  <li key={x.id} className="flex items-baseline justify-between gap-4 py-3">
                    <span>
                      <span className="font-semibold">{x.task}</span>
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
              <p className="text-muted">{t.home.noUpcoming}</p>
            )}
          </section>
        </div>
      )}

      <section>
        <h2 className="text-xl">{t.home.how}</h2>
        <ol className="mt-5 grid gap-x-8 gap-y-7 sm:grid-cols-2 xl:grid-cols-4">
          {t.home.steps.map(([title, text], i) => (
            <li key={title} className="border-t-2 border-petrol pt-4">
              <h3 className="text-lg">
                {i + 1}. {title}
              </h3>
              <p className="mt-2 text-muted">{text}</p>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}
