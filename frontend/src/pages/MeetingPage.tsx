import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Download, Pause, Pencil, Play, Search, SendHorizontal, Trash2 } from "lucide-react";
import { memo, useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { api, type Line, type Meeting } from "../api";
import { Timeline, type Pin } from "../components/Lanes";
import { TemplatePicker } from "../components/MeetingOptions";
import { AddTask, TaskCard } from "../components/TaskCard";
import { Dialog, JobPanel, Notice, Tags, Voice, errorText, useFail, useToast } from "../components/ui";
import { useLang, useT } from "../i18n";
import { clock, lineAt, matches, split, whenText } from "../lib";
import { useLive } from "../live";

const SPEEDS = [1, 1.25, 1.5, 2];

export function MeetingPage() {
  const { id = "" } = useParams();
  const [params] = useSearchParams();
  const t = useT();
  const { job } = useLive();
  const query = useQuery({ queryKey: ["meeting", id], queryFn: () => api.meeting(id) });
  const player = usePlayer(Number(params.get("t")) || 0);
  const mine = job?.session === id && job.status !== "done" ? job : null;

  if (query.isPending) return <p className="text-muted">{t.loading}</p>;
  if (query.isError)
    return (
      <div className="space-y-4">
        {mine ? <JobPanel job={mine} /> : <Notice tone="bad">{errorText(query.error, t)}</Notice>}
        <Link to="/meetings" className="link">
          {t.meetings.title}
        </Link>
      </div>
    );

  const m = query.data;
  return (
    <>
      <Header meeting={m} />
      {mine && (
        <div className="mb-8">
          <JobPanel job={mine} />
        </div>
      )}
      <PlayerBar meeting={m} player={player} />
      <div className="mt-8 grid items-start gap-x-10 gap-y-10 lg:grid-cols-[6fr_5fr]">
        <Notes meeting={m} onListen={player.playFrom} working={job?.status === "running"} />
        {m.segments.length > 0 && <Transcript lines={m.segments} player={player} />}
      </div>
    </>
  );
}

// --- player ---------------------------------------------------------------------------

interface Player {
  audio: React.RefObject<HTMLAudioElement | null>;
  time: number;
  playing: boolean;
  setPlaying: (v: boolean) => void;
  seek: (time: number) => void;
  playFrom: (time: number) => void;
}

function usePlayer(start: number): Player {
  const audio = useRef<HTMLAudioElement>(null);
  const [time, setTime] = useState(start);
  const [playing, setPlaying] = useState(false);

  const seek = useCallback((to: number) => {
    setTime(to);
    if (audio.current) audio.current.currentTime = to;
  }, []);
  const playFrom = useCallback(
    (to: number) => {
      seek(to);
      void audio.current?.play().catch(() => {}); // the audio element reports the reason
    },
    [seek],
  );
  // timeupdate fires only four times a second; follow the audio more closely while it plays
  useEffect(() => {
    if (!playing) return;
    const timer = setInterval(() => audio.current && setTime(audio.current.currentTime), 100);
    return () => clearInterval(timer);
  }, [playing]);

  return { audio, time, playing, setPlaying, seek, playFrom };
}

function PlayerBar({ meeting: m, player }: { meeting: Meeting; player: Player }) {
  const t = useT();
  const { audio, time, playing, setPlaying, seek } = player;
  const [speed, setSpeed] = useState(1);
  const [broken, setBroken] = useState(false);
  const lanes = useQuery({
    queryKey: ["waveform", m.id],
    queryFn: () => api.waveform(m.id),
    enabled: m.has_audio,
    staleTime: Infinity,
  });
  const pins = useMemo<Pin[]>(
    () => [
      ...(m.analysis?.decisions ?? []).flatMap((x) =>
        x.timestamp === null || x.superseded_by !== null
          ? []
          : [{ kind: "decision" as const, time: x.timestamp, text: x.text }],
      ),
      ...m.tasks.flatMap((x) =>
        x.timestamp === null ? [] : [{ kind: "task" as const, time: x.timestamp, text: x.task }],
      ),
    ],
    [m],
  );
  const duration = m.duration ?? 0;
  if (!m.has_audio || broken) return <p className="text-muted">{t.meeting.noAudio}</p>;

  const toggle = () => (playing ? audio.current?.pause() : void audio.current?.play());
  return (
    <section className="rounded-xl bg-paper px-5 pt-4 pb-5 sm:px-7">
      <audio
        ref={audio}
        src={api.audioUrl(m.id)}
        preload="metadata"
        onLoadedMetadata={(e) => time > 0 && (e.currentTarget.currentTime = time)}
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onError={() => setBroken(true)}
      />
      <Timeline lanes={lanes.data ?? {}} duration={duration} time={time} pins={pins} onSeek={seek} />
      <div className="mt-4 flex flex-wrap items-center gap-4">
        <button
          type="button"
          onClick={toggle}
          className="grid size-12 place-items-center rounded-full bg-petrol text-white hover:bg-petrol-soft"
          aria-label={playing ? t.meeting.pause : t.meeting.play}
        >
          {playing ? <Pause size={20} fill="currentColor" /> : <Play size={20} fill="currentColor" className="ml-0.5" />}
        </button>
        <span className="num text-lg font-semibold">
          {clock(time)} <span className="font-normal text-muted">/ {clock(duration)}</span>
        </span>
        <label className="flex items-center gap-2 text-sm text-muted">
          {t.meeting.speed}
          <select
            value={speed}
            className="rounded bg-fog px-2 py-1 font-semibold text-ink"
            onChange={(e) => {
              const value = Number(e.target.value);
              setSpeed(value);
              if (audio.current) audio.current.playbackRate = value;
            }}
          >
            {SPEEDS.map((x) => (
              <option key={x} value={x}>
                {x}×
              </option>
            ))}
          </select>
        </label>
        {lanes.data?.mic && (
          <span className="ml-auto flex gap-5">
            <Voice channel="mic" />
            <Voice channel="system" />
          </span>
        )}
      </div>
    </section>
  );
}

// --- transcript -----------------------------------------------------------------------

function Transcript({ lines, player }: { lines: Line[]; player: Player }) {
  const t = useT();
  const [query, setQuery] = useState("");
  const box = useRef<HTMLOListElement>(null);
  const active = lineAt(lines, player.time);

  useEffect(() => {
    if (!player.playing || query) return;
    const list = box.current;
    const row = list?.querySelector<HTMLElement>(`[data-line="${active}"]`);
    // scrolls the list only, never the page
    if (list && row) list.scrollTo({ top: row.offsetTop - list.clientHeight / 3, behavior: "smooth" });
  }, [active, player.playing, query]);

  const shown = lines.map((line, i) => [line, i] as const).filter(([x]) => matches(query, x.text));
  return (
    <section className="min-w-0 lg:sticky lg:top-6">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl">{t.meeting.transcript}</h2>
        <label className="relative block w-60 max-w-full">
          <Search size={16} className="absolute top-1/2 left-3 -translate-y-1/2 text-muted" />
          <input
            type="search"
            className="field min-h-9 py-1.5 pl-9"
            placeholder={t.meeting.search}
            aria-label={t.meeting.search}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
      </div>
      <ol ref={box} className="scroll-thin relative max-h-[70dvh] overflow-y-auto rounded-xl bg-paper p-2">
        {shown.map(([line, i]) => (
          <Row key={i} line={line} index={i} active={i === active && player.time > 0} query={query} onPlay={player.playFrom} />
        ))}
        {shown.length === 0 && <li className="p-4 text-muted">{t.meeting.noMatch}</li>}
      </ol>
    </section>
  );
}

const Row = memo(function Row({ line, index, active, query, onPlay }: { line: Line; index: number; active: boolean; query: string; onPlay: (time: number) => void }) {
  const edge = line.channel === "mic" ? "border-me" : line.channel === "system" ? "border-other" : "border-line";
  return (
    <li data-line={index}>
      <button
        type="button"
        onClick={() => onPlay(line.start)}
        aria-current={active || undefined}
        className={`grid w-full grid-cols-[3.2rem_1fr] gap-2 rounded-lg px-2.5 py-2 text-left transition-colors ${active ? "bg-other-soft" : "hover:bg-fog"}`}
      >
        <time className="num pt-0.5 text-sm text-muted">{clock(line.start)}</time>
        <span className={`border-l-3 pl-3 ${edge}`}>
          <Voice channel={line.channel} speaker={line.speaker} />
          <span className="block">
            {split(line.text, query).map((x, i) =>
              x.hit ? (
                <mark key={i} className="rounded-sm bg-me/40 text-ink">
                  {x.text}
                </mark>
              ) : (
                x.text
              ),
            )}
          </span>
        </span>
      </button>
    </li>
  );
});

// --- notes ----------------------------------------------------------------------------

type Tab = "summary" | "tasks" | "ask" | "details";

function Notes({ meeting: m, onListen, working }: { meeting: Meeting; onListen: (time: number) => void; working: boolean }) {
  const t = useT();
  const [tab, setTab] = useState<Tab>("summary");
  const [history, setHistory] = useState<Message[]>([]);
  const tabs: [Tab, string][] = [
    ["summary", t.meeting.summary],
    ["tasks", t.meeting.tasks],
    ["ask", t.meeting.ask],
    ["details", t.meeting.details],
  ];
  if (!m.analysis && !working)
    return (
      <div className="space-y-4">
        <Notice>{m.segments.length ? t.meeting.notAnalyzed : t.meeting.notTranscribed}</Notice>
        <AnalyzeButton meeting={m} template={m.template} main />
      </div>
    );
  if (!m.analysis) return <div />;

  return (
    <section className="min-w-0">
      <div role="tablist" className="scroll-thin mb-6 flex gap-6 overflow-x-auto border-b border-line">
        {tabs.map(([key, label]) => (
          <button
            key={key}
            role="tab"
            type="button"
            aria-selected={tab === key}
            onClick={() => setTab(key)}
            className={`-mb-px border-b-3 pb-2.5 font-display text-lg font-semibold whitespace-nowrap ${tab === key ? "border-petrol text-ink" : "border-transparent text-muted hover:text-ink"}`}
          >
            {label}
            {key === "tasks" && m.tasks.length > 0 && (
              <span className="num ml-2 text-base font-normal text-muted">{m.tasks.length}</span>
            )}
          </button>
        ))}
      </div>
      <div role="tabpanel">
        {tab === "summary" && <Summary meeting={m} onListen={onListen} />}
        {tab === "tasks" && (
          <div className="space-y-4">
            <AddTask session={m.id} />
            {m.tasks.length === 0 && <p className="text-muted">{t.meeting.none}</p>}
            <ul className="divide-y divide-line">
              {m.tasks.map((x) => (
                <li key={x.id} className="py-4">
                  <TaskCard task={x} onListen={onListen} />
                </li>
              ))}
            </ul>
          </div>
        )}
        {tab === "ask" && <Ask meeting={m} history={history} setHistory={setHistory} working={working} />}
        {tab === "details" && <Details meeting={m} />}
      </div>
    </section>
  );
}

function Listen({ time, onListen }: { time: number | null; onListen: (time: number) => void }) {
  const t = useT();
  if (time === null) return null;
  return (
    <button
      type="button"
      title={t.tasks.listen}
      onClick={() => onListen(time)}
      className="num inline-flex items-center gap-1 text-sm font-semibold text-other-ink underline-offset-4 hover:underline"
    >
      <Play size={12} fill="currentColor" /> {clock(time)}
    </button>
  );
}

function Summary({ meeting: m, onListen }: { meeting: Meeting; onListen: (time: number) => void }) {
  const t = useT();
  const a = m.analysis!;
  return (
    <div className="space-y-9">
      <p className="max-w-[68ch] text-lg whitespace-pre-line">{a.summary}</p>
      {a.sections.length > 0 && (
        <div className="grid gap-x-8 gap-y-6 sm:grid-cols-2">
          {a.sections.map((s) => (
            <div key={s.title}>
              <h3 className="text-lg">{s.title}</h3>
              <ul className="mt-2 list-disc space-y-1.5 pl-5 marker:text-other">
                {s.items.map((x) => (
                  <li key={x}>{x}</li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}
      <div>
        <h3 className="text-lg">{t.meeting.decisions}</h3>
        {a.decisions.length === 0 ? (
          <p className="mt-2 text-muted">{t.meeting.none}</p>
        ) : (
          <ol className="mt-1 divide-y divide-line">
            {a.decisions.map((d, i) => {
              const replaced = d.superseded_by !== null;
              return (
                <li key={i} className="grid grid-cols-[1.5rem_1fr] gap-2 py-3.5">
                  <span className="num font-semibold text-muted">{i + 1}.</span>
                  <div>
                    <p className={`font-semibold ${replaced ? "text-muted line-through" : ""}`}>{d.text}</p>
                    <p className="mt-0.5 text-sm text-muted">“{d.evidence}”</p>
                    <p className="mt-1 flex flex-wrap gap-x-4 text-sm">
                      <Listen time={d.timestamp} onListen={onListen} />
                      {replaced && <span className="text-me-ink">{t.meeting.replaced(d.superseded_by! + 1)}</span>}
                      {d.warnings.map((w) => (
                        <span key={w} className="text-me-ink">
                          {w}
                        </span>
                      ))}
                    </p>
                  </div>
                </li>
              );
            })}
          </ol>
        )}
      </div>
    </div>
  );
}

interface Message {
  role: "user" | "assistant";
  content: string;
}

function Ask({ meeting: m, history, setHistory, working }: { meeting: Meeting; history: Message[]; setHistory: (h: Message[]) => void; working: boolean }) {
  const t = useT();
  const fail = useFail();
  const [asking, setAsking] = useState(false);
  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const input = e.currentTarget.elements.namedItem("question") as HTMLInputElement;
    const question = input.value.trim();
    if (!question || asking) return;
    input.value = "";
    const before = history;
    const show = (answer: string) =>
      setHistory([...before, { role: "user", content: question }, { role: "assistant", content: answer }]);
    show("");
    setAsking(true);
    try {
      await api.chat(m.id, question, before, show);
    } catch (error) {
      setHistory(before);
      input.value = question; // nothing typed is lost
      fail(error);
    } finally {
      setAsking(false);
    }
  };
  return (
    <div>
      <p className="max-w-[68ch] text-sm text-muted">{t.meeting.askIntro}</p>
      <div className="my-5 space-y-5" aria-live="polite">
        {history.map((x, i) =>
          x.role === "user" ? (
            <p key={i} className="ml-auto w-fit max-w-[85%] rounded-xl rounded-br-sm bg-petrol px-4 py-2.5 text-white">
              {x.content}
            </p>
          ) : (
            <p key={i} className="max-w-[68ch] whitespace-pre-line">
              {x.content || <span className="rec-dot inline-block size-2.5 rounded-full bg-other" />}
            </p>
          ),
        )}
      </div>
      <form onSubmit={submit} className="flex gap-2">
        <input name="question" className="field" maxLength={2000} autoComplete="off" placeholder={t.meeting.askPh} aria-label={t.meeting.ask} disabled={working} />
        <button className="btn-main" disabled={asking || working}>
          <SendHorizontal size={18} /> {t.meeting.send}
        </button>
      </form>
    </div>
  );
}

function AnalyzeButton({ meeting: m, template, main = false }: { meeting: Meeting; template: string; main?: boolean }) {
  const t = useT();
  const fail = useFail();
  const { live, job } = useLive();
  const run = useMutation({ mutationFn: () => api.analyze(m.id, template, m.analysis !== null), onError: fail });
  const label = m.analysis ? t.meeting.reanalyze : m.segments.length ? t.meeting.analyze : t.meeting.transcribe;
  return (
    <button
      type="button"
      className={main ? "btn-main" : "btn-plain"}
      disabled={run.isPending || live !== null || job?.status === "running"}
      onClick={() => run.mutate()}
    >
      {label}
    </button>
  );
}

function Details({ meeting: m }: { meeting: Meeting }) {
  const t = useT();
  const a = m.analysis!;
  const [template, setTemplate] = useState(m.template);
  return (
    <div className="space-y-9">
      <div className="space-y-4">
        <TemplatePicker value={template} onChange={setTemplate} />
        <AnalyzeButton meeting={m} template={template} />
        <p className="text-sm text-muted">{t.meeting.reanalyzeHint}</p>
      </div>
      <div>
        <h3 className="text-lg">{t.meeting.models}</h3>
        <p className="mt-1">{[m.whisper && `Whisper ${m.whisper}`, a.model].filter(Boolean).join(", ")}</p>
      </div>
      {a.rejected.length > 0 && (
        <div>
          <h3 className="text-lg">{t.meeting.rejected}</h3>
          <p className="mt-1 text-sm text-muted">{t.meeting.rejectedHint}</p>
          <ul className="mt-2 divide-y divide-line">
            {a.rejected.map((x, i) => (
              <li key={i} className="py-3">
                <span className="font-semibold">{x.kind}:</span> {x.content}
                <span className="block text-sm text-muted">{x.reason}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

// --- header ---------------------------------------------------------------------------

function Header({ meeting: m }: { meeting: Meeting }) {
  const t = useT();
  const lang = useLang();
  const [dialog, setDialog] = useState<"edit" | "delete" | null>(null);
  const close = () => setDialog(null);
  return (
    <header className="mb-7">
      <Link to="/meetings" className="mb-3 inline-flex items-center gap-1.5 font-medium text-muted hover:text-ink">
        <ArrowLeft size={17} /> {t.meeting.back}
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-3xl break-words">{m.title}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-muted">
            <time>{whenText(m, lang)}</time>
            <Tags tags={m.tags} />
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {m.segments.length > 0 && <ExportMenu meeting={m} />}
          <button type="button" className="btn-plain" onClick={() => setDialog("edit")}>
            <Pencil size={16} /> {t.meeting.edit}
          </button>
          <button type="button" className="btn-plain px-3" aria-label={t.delete} onClick={() => setDialog("delete")}>
            <Trash2 size={17} />
          </button>
        </div>
      </div>
      <Dialog title={t.meeting.editTitle} open={dialog === "edit"} onClose={close}>
        <EditForm meeting={m} onDone={close} />
      </Dialog>
      <Dialog title={t.meeting.deleteTitle} open={dialog === "delete"} onClose={close}>
        <DeleteForm meeting={m} onDone={close} />
      </Dialog>
    </header>
  );
}

function ExportMenu({ meeting: m }: { meeting: Meeting }) {
  const t = useT();
  const menu = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    const close = (e: Event) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !menu.current?.contains(e.target as Node))
        menu.current?.removeAttribute("open");
    };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("pointerdown", close);
      document.removeEventListener("keydown", close);
    };
  }, []);
  const kinds = [
    ...(m.analysis ? (["md"] as const) : []),
    ...(m.tasks.some((x) => x.due_date && x.status !== "done") ? (["ics"] as const) : []),
    "txt" as const,
    ...(m.analysis ? (["json"] as const) : []),
  ];
  return (
    <details ref={menu} className="relative">
      <summary className="btn-plain list-none [&::-webkit-details-marker]:hidden">
        <Download size={17} /> {t.meeting.export}
      </summary>
      <div className="absolute left-0 z-20 mt-1.5 min-w-56 rounded-lg border border-line bg-paper p-1.5 sm:right-0 sm:left-auto">
        {kinds.map((k) => (
          <a
            key={k}
            href={api.exportUrl(m.id, k)}
            download
            className="block rounded-md px-3 py-2 hover:bg-fog"
            onClick={() => menu.current?.removeAttribute("open")}
          >
            {t.meeting.exports[k]}
          </a>
        ))}
      </div>
    </details>
  );
}

function FormField({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1.5 block font-semibold">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-sm text-muted">{hint}</span>}
    </label>
  );
}

function EditForm({ meeting: m, onDone }: { meeting: Meeting; onDone: () => void }) {
  const t = useT();
  const fail = useFail();
  const queries = useQueryClient();
  const save = useMutation({
    mutationFn: (changes: { title?: string; tags: string[]; date: string }) => api.editMeeting(m.id, changes),
    onSuccess: async () => {
      await queries.invalidateQueries({ queryKey: ["meeting", m.id] });
      void queries.invalidateQueries({ queryKey: ["meetings"] });
      void queries.invalidateQueries({ queryKey: ["tasks"] });
      onDone();
    },
    onError: fail,
  });
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    const title = String(data.get("title")).trim();
    save.mutate({
      title: title !== m.title ? title : undefined, // an untouched title may still improve later
      tags: String(data.get("tags")).split(","),
      date: String(data.get("date")),
    });
  };
  return (
    <form onSubmit={submit} className="space-y-5">
      <FormField label={t.meeting.fTitle}>
        <input name="title" className="field" required maxLength={100} defaultValue={m.title} />
      </FormField>
      <FormField label={t.meeting.fTags} hint={t.meeting.fTagsHint}>
        <input name="tags" className="field" defaultValue={m.tags.join(", ")} />
      </FormField>
      <FormField label={t.options.date} hint={t.options.dateHint}>
        <input name="date" type="date" required className="field w-auto" defaultValue={m.when.slice(0, 10)} />
      </FormField>
      <div className="flex justify-end gap-2">
        <button type="button" className="btn-plain" onClick={onDone}>
          {t.cancel}
        </button>
        <button className="btn-main" disabled={save.isPending}>
          {t.save}
        </button>
      </div>
    </form>
  );
}

function DeleteForm({ meeting: m, onDone }: { meeting: Meeting; onDone: () => void }) {
  const t = useT();
  const fail = useFail();
  const toast = useToast();
  const navigate = useNavigate();
  const queries = useQueryClient();
  const remove = useMutation({
    mutationFn: () => {
      // the open player would keep the audio file locked on Windows
      document.querySelectorAll("audio").forEach((x) => {
        x.removeAttribute("src");
        x.load();
      });
      return api.deleteMeeting(m.id);
    },
    onSuccess: () => {
      queries.removeQueries({ queryKey: ["meeting", m.id] });
      void queries.invalidateQueries({ queryKey: ["meetings"] });
      void queries.invalidateQueries({ queryKey: ["tasks"] });
      toast({ text: t.meeting.deleted });
      navigate("/meetings");
    },
    onError: (error) => {
      onDone();
      fail(error);
    },
  });
  return (
    <div>
      <p>{t.meeting.deleteText(m.title, m.tasks.length)}</p>
      <div className="mt-6 flex justify-end gap-2">
        <button type="button" className="btn-plain" onClick={onDone}>
          {t.cancel}
        </button>
        <button type="button" className="btn-stop" disabled={remove.isPending} onClick={() => remove.mutate()}>
          {t.delete}
        </button>
      </div>
    </div>
  );
}
