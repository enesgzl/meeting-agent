import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CalendarDays, Play, Plus, Trash2, UserRound } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { api, type Task, type TaskStatus } from "../api";
import { useLang, useT } from "../i18n";
import { clock, dayText, daysLeft, dueText, initials, isoDay } from "../lib";
import { useFail, useToast } from "./ui";

export const STATUSES: TaskStatus[] = ["open", "doing", "done"];

export function useTaskActions() {
  const queries = useQueryClient();
  const fail = useFail();
  const toast = useToast();
  const t = useT();
  const refresh = () => {
    void queries.invalidateQueries({ queryKey: ["tasks"] });
    void queries.invalidateQueries({ queryKey: ["meeting"] });
    void queries.invalidateQueries({ queryKey: ["meetings"] });
  };
  const edit = useMutation({
    mutationFn: ({ id, ...changes }: Partial<Task> & { id: number }) => api.editTask(id, changes),
    // shown at once; the refetch afterwards also undoes it if the server refused
    onMutate: ({ id, ...changes }) =>
      queries.setQueryData<Task[]>(["tasks"], (old) =>
        old?.map((x) => (x.id === id ? { ...x, ...changes } : x)),
      ),
    onError: fail,
    onSettled: refresh,
  });
  const add = useMutation({ mutationFn: api.addTask, onError: fail, onSettled: refresh });
  const restore = useMutation({ mutationFn: api.restoreTask, onError: fail, onSettled: refresh });
  const remove = useMutation({
    mutationFn: api.deleteTask,
    onSuccess: (_, id) =>
      toast({ text: t.tasks.deleted, action: { label: t.undo, run: () => restore.mutate(id) } }),
    onError: fail,
    onSettled: refresh,
  });
  return { edit: edit.mutate, add: add.mutate, remove: remove.mutate };
}

/** Text that is edited in place; saved on Enter or when leaving the field. */
function Inline({ value, label, placeholder, onSave, className = "" }: { value: string; label: string; placeholder?: string; onSave: (v: string) => void; className?: string }) {
  const [draft, setDraft] = useState<string | null>(null);
  const save = () => {
    if (draft !== null && draft.trim() !== value) onSave(draft.trim());
    setDraft(null);
  };
  return (
    <textarea
      rows={1}
      aria-label={label}
      placeholder={placeholder}
      value={draft ?? value}
      onChange={(e) => setDraft(e.target.value.replace(/\n/g, " "))}
      onBlur={save}
      onKeyDown={(e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          e.currentTarget.blur();
        }
        if (e.key === "Escape") setDraft(null);
      }}
      className={`-mx-1.5 field-sizing-content resize-none rounded px-1.5 hover:bg-fog focus:bg-fog ${className}`}
    />
  );
}

/** The person's initials, or an empty seat. */
export function Avatar({ name }: { name: string | null }) {
  return (
    <span
      aria-hidden
      className={`grid size-7 shrink-0 place-items-center rounded-full text-[0.7rem] font-semibold ${name ? "bg-other-soft text-other-ink" : "border border-dashed border-muted/50 text-muted"}`}
    >
      {name ? initials(name) : <UserRound size={14} />}
    </span>
  );
}

/** Shows the date in words; a click opens the browser's calendar. */
function DateChip({ task }: { task: Task }) {
  const t = useT();
  const lang = useLang();
  const { edit } = useTaskActions();
  const due = task.due_date;
  const left = due && task.status !== "done" ? daysLeft(due) : null;
  const tone = left === null ? "text-muted" : left < 0 ? "bg-brick-soft text-brick" : left <= 1 ? "bg-me-soft text-me-ink" : "text-ink";
  return (
    <label
      className={`relative inline-flex items-center gap-1.5 rounded-md border border-line px-2 py-0.5 text-sm font-medium hover:border-muted/60 has-focus-visible:outline-2 has-focus-visible:outline-other ${tone}`}
    >
      <CalendarDays size={14} />
      {due ? (left === null || left > 7 ? dayText(due, lang) : dueText(due, t, lang)) : task.due_text || t.tasks.date}
      <input
        type="date"
        aria-label={t.tasks.date}
        title={due ? dayText(due, lang, true) : t.tasks.date}
        value={due ?? ""}
        onClick={(e) => e.currentTarget.showPicker?.()}
        onChange={(e) => edit({ id: task.id, due_date: e.target.value || null })}
        className="absolute inset-0 size-full cursor-pointer opacity-0"
      />
    </label>
  );
}

export function TaskCard({ task, showMeeting = false, onListen }: { task: Task; showMeeting?: boolean; onListen?: (time: number) => void }) {
  const t = useT();
  const { edit, remove } = useTaskActions();
  const done = task.status === "done";
  const listen = task.timestamp !== null && (
    <>
      <Play size={12} fill="currentColor" className="shrink-0" /> <span className="num">{clock(task.timestamp)}</span>
    </>
  );
  const chip = "inline-flex min-w-0 items-center gap-1.5 text-sm font-medium text-other-ink hover:underline underline-offset-4";
  const status = (
    <select
      aria-label={t.tasks.changeStatus}
      value={task.status}
      onChange={(e) => edit({ id: task.id, status: e.target.value as TaskStatus })}
      className="rounded-md border border-line bg-paper px-1.5 py-0.5 text-sm font-medium hover:border-muted/60"
    >
      {STATUSES.map((s) => (
        <option key={s} value={s}>
          {t.tasks.status[s]}
        </option>
      ))}
    </select>
  );
  return (
    <div className="group/task">
      <div className="flex items-start gap-1">
        <Inline
          value={task.task}
          label={t.tasks.title}
          onSave={(v) => v && edit({ id: task.id, task: v })}
          className={`flex-1 leading-snug font-semibold ${done ? "text-muted line-through" : ""}`}
        />
        <button
          type="button"
          className="btn-icon -mt-1.5 -mr-2 md:opacity-0 md:group-focus-within/task:opacity-100 md:group-hover/task:opacity-100"
          aria-label={`${t.delete}: ${task.task}`}
          onClick={() => remove(task.id)}
        >
          <Trash2 size={16} />
        </button>
      </div>
      {task.evidence && <p className="mt-1 text-sm text-muted">“{task.evidence}”</p>}
      <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2">
        <span className="flex items-center gap-2.5 text-sm">
          <Avatar name={task.person} />
          <Inline
            value={task.person ?? ""}
            label={t.tasks.person}
            placeholder={t.tasks.noPerson}
            onSave={(v) => edit({ id: task.id, person: v })}
            className="min-w-14"
          />
        </span>
        <DateChip task={task} />
        {!showMeeting && status}
        {!showMeeting && listen && onListen && (
          <button type="button" className={chip} title={t.tasks.listen} onClick={() => onListen(task.timestamp!)}>
            {listen}
          </button>
        )}
      </div>
      {showMeeting && (
        <div className="mt-3 flex items-center justify-between gap-3 border-t border-line pt-3">
          {task.meeting ? (
            <Link
              className={chip}
              title={task.meeting}
              to={`/meetings/${encodeURIComponent(task.session!)}${task.timestamp === null ? "" : `?t=${Math.floor(task.timestamp)}`}`}
            >
              {listen} <span className="truncate">{task.meeting}</span>
            </Link>
          ) : (
            <span />
          )}
          <span className="shrink-0">{status}</span>
        </div>
      )}
    </div>
  );
}

export function AddTask({ session }: { session?: string }) {
  const t = useT();
  const { add } = useTaskActions();
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = e.currentTarget;
    const data = new FormData(form);
    const task = String(data.get("task")).trim();
    if (!task) return;
    add({ task, person: String(data.get("person")), due_date: String(data.get("due")) || null, session });
    form.reset();
    form.querySelector("input")?.focus();
  };
  return (
    <form onSubmit={submit} className="flex flex-wrap gap-2">
      <input name="task" className="field min-w-48 flex-[3]" placeholder={t.tasks.addPh} aria-label={t.tasks.addPh} />
      <input name="person" className="field min-w-28 flex-1" placeholder={t.tasks.person} aria-label={t.tasks.person} />
      <input name="due" type="date" min={isoDay()} className="field w-auto" aria-label={t.tasks.date} />
      <button className="btn-plain">
        <Plus size={17} /> {t.tasks.add}
      </button>
    </form>
  );
}
