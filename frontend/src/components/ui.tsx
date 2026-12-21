import { CircleAlert, X } from "lucide-react";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { Link } from "react-router";
import { ApiError, type Channel, type Job, type MeetingRow } from "../api";
import { useLang, useT, type Texts } from "../i18n";
import { clock, whenText } from "../lib";

export function errorText(error: unknown, t: Texts): string {
  const code = error instanceof ApiError ? error.code : "unexpected";
  return t.errors[code] ?? t.errors.unexpected!;
}

export function Notice({ children, tone = "info" }: { children: ReactNode; tone?: "info" | "bad" }) {
  const colors = tone === "bad" ? "bg-brick-soft text-brick" : "bg-me-soft text-me-ink";
  return (
    <div role={tone === "bad" ? "alert" : "status"} className={`flex items-start gap-2.5 rounded-lg px-4 py-3 ${colors}`}>
      <CircleAlert size={19} className="mt-0.5 shrink-0" />
      <div className="min-w-0 break-words">{children}</div>
    </div>
  );
}

export function Page({ title, lead, action, children }: { title: string; lead?: string; action?: ReactNode; children: ReactNode }) {
  return (
    <>
      <header className="mb-7 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl">{title}</h1>
          {lead && <p className="mt-2 max-w-[60ch] text-muted">{lead}</p>}
        </div>
        {action}
      </header>
      {children}
    </>
  );
}

export function Voice({ channel, speaker }: { channel: Channel | null; speaker?: string | null }) {
  const t = useT();
  if (!channel) return speaker ? <span className="text-sm font-semibold text-muted">{speaker}</span> : null;
  const mine = channel === "mic";
  return (
    <span className={`text-sm font-semibold ${mine ? "text-me-ink" : "text-other-ink"}`}>
      {mine ? t.me : t.others}
    </span>
  );
}

export function Tags({ tags }: { tags: string[] }) {
  if (!tags.length) return null;
  return (
    <span className="flex flex-wrap gap-1.5">
      {tags.map((x) => (
        <span key={x} className="rounded bg-other-soft px-1.5 text-sm font-medium text-other-ink">
          #{x}
        </span>
      ))}
    </span>
  );
}

export function MeetingLink({ meeting: m }: { meeting: MeetingRow }) {
  const t = useT();
  const lang = useLang();
  return (
    <Link
      to={`/meetings/${encodeURIComponent(m.id)}`}
      className="grid gap-x-6 gap-y-1 px-5 py-4 transition-colors hover:bg-fog sm:grid-cols-[1fr_auto] sm:items-center"
    >
      <span className="min-w-0">
        <span className="block truncate text-lg font-semibold">{m.title}</span>
        <span className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-muted">
          <time>{whenText(m, lang)}</time>
          <Tags tags={m.tags} />
        </span>
      </span>
      <span className="flex items-center gap-4 text-sm sm:flex-col sm:items-end sm:gap-1">
        {m.duration ? <span className="num text-base font-semibold">{clock(m.duration)}</span> : null}
        {m.state !== "ready" ? (
          <span className="font-semibold text-me-ink">{t.meetings.state[m.state]}</span>
        ) : (
          m.open_tasks > 0 && <span className="text-muted">{t.meetings.openTasks(m.open_tasks)}</span>
        )}
      </span>
    </Link>
  );
}

/** Progress of the background job, with the summary as it is written. */
export function JobPanel({ job }: { job: Job }) {
  const t = useT();
  if (job.status === "error") {
    return (
      <Notice tone="bad">
        <p>{t.errors[job.error ?? ""] ?? t.errors.unexpected}</p>
        {job.detail && !["ollama_down", "no_speech"].includes(job.error ?? "") && (
          <p className="mt-1 text-sm opacity-80">{job.detail}</p>
        )}
      </Notice>
    );
  }
  const part = job.total ? Math.min(1, job.done / job.total) : null;
  return (
    <section className="rounded-xl border border-line bg-paper p-6" aria-live="polite">
      <div className="flex items-baseline justify-between gap-4">
        <h2 className="text-xl">{t.job[job.stage] ?? t.job.starting}</h2>
        {job.stage === "transcribing" && job.total > 0 && (
          <span className="num text-muted">
            {clock(job.done)} / {clock(job.total)}
          </span>
        )}
      </div>
      <div
        role="progressbar"
        aria-label={t.job[job.stage]}
        aria-valuenow={part === null ? undefined : Math.round(part * 100)}
        className="mt-4 h-2 overflow-hidden rounded-full bg-fog"
      >
        <div
          className={`h-full rounded-full bg-other transition-[width] duration-300 ${part === null ? "rec-dot" : ""}`}
          style={{ width: part === null ? "100%" : `${Math.max(2, part * 100)}%` }}
        />
      </div>
      {job.summary && <p className="mt-5 max-w-[72ch] whitespace-pre-line">{job.summary}</p>}
      <p className="mt-4 text-sm text-muted">{t.job.leave}</p>
    </section>
  );
}

export function Dialog({ title, open, onClose, children }: { title: string; open: boolean; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  const t = useT();
  useEffect(() => {
    if (open) ref.current?.showModal();
    else ref.current?.close();
  }, [open]);
  return (
    <dialog
      ref={ref}
      onClose={onClose}
      aria-label={title}
      className="m-auto w-[min(30rem,calc(100vw-2rem))] rounded-xl bg-paper p-6 text-ink"
    >
      <div className="mb-5 flex items-start justify-between gap-4">
        <h2 className="text-xl">{title}</h2>
        <button type="button" className="btn-icon -mt-1.5 -mr-2" onClick={onClose} aria-label={t.close}>
          <X size={19} />
        </button>
      </div>
      {open && children}
    </dialog>
  );
}

interface Toast {
  text: string;
  bad?: boolean;
  action?: { label: string; run: () => void };
}

const ToastContext = createContext<(toast: Toast) => void>(() => {});
export const useToast = () => useContext(ToastContext);

export function useFail() {
  const toast = useToast();
  const t = useT();
  return useCallback((error: unknown) => toast({ text: errorText(error, t), bad: true }), [toast, t]);
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<Toast | null>(null);
  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(null), toast.action || toast.bad ? 8000 : 3500);
    return () => clearTimeout(timer);
  }, [toast]);
  return (
    <ToastContext.Provider value={setToast}>
      {children}
      <div aria-live="polite" className="pointer-events-none fixed inset-x-0 bottom-20 z-50 flex justify-center px-4 md:bottom-6">
        {toast && (
          <div
            className={`pointer-events-auto flex max-w-xl items-center gap-4 rounded-lg px-4 py-3 text-white ${toast.bad ? "bg-brick" : "bg-petrol-deep"}`}
          >
            <span>{toast.text}</span>
            {toast.action && (
              <button
                type="button"
                className="font-bold underline underline-offset-4"
                onClick={() => {
                  toast.action!.run();
                  setToast(null);
                }}
              >
                {toast.action.label}
              </button>
            )}
          </div>
        )}
      </div>
    </ToastContext.Provider>
  );
}
