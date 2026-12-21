/** Typed access to the local API (src/meeting_agent/api). */

export interface Status {
  version: string;
  language: "tr" | "en";
  whisper_model: string;
  whisper_models: string[];
  llm_model: string;
  mic_device: string;
  data_dir: string;
  templates: string[];
}

export interface Health {
  whisper_ready: boolean;
  ollama: boolean;
  llm_models: string[];
  llm_ready: boolean;
}

export interface MeetingRow {
  id: string;
  title: string;
  when: string;
  has_time: boolean;
  duration: number | null;
  tags: string[];
  state: "audio" | "transcript" | "ready";
  open_tasks: number;
}

export type Channel = "mic" | "system";

export interface Line {
  start: number;
  end: number;
  speaker: string | null;
  channel: Channel | null;
  text: string;
}

export type TaskStatus = "open" | "doing" | "done";

export interface Task {
  id: number;
  session: string | null;
  meeting: string | null;
  task: string;
  person: string | null;
  due_text: string | null;
  due_date: string | null;
  status: TaskStatus;
  evidence: string | null;
  timestamp: number | null;
}

export interface Decision {
  text: string;
  evidence: string;
  timestamp: number | null;
  superseded_by: number | null;
  warnings: string[];
}

export interface Analysis {
  summary: string;
  sections: { title: string; items: string[] }[];
  decisions: Decision[];
  rejected: { kind: string; content: string; reason: string }[];
  model: string | null;
  windows: number;
  llm_calls: number;
}

export interface Meeting extends MeetingRow {
  template: string;
  terms: string;
  has_audio: boolean;
  whisper: string | null;
  segments: Line[];
  tasks: Task[];
  analysis: Analysis | null;
}

export type Waveform = Partial<Record<Channel | "audio", number[]>>;

export interface Job {
  id: string;
  kind: "upload" | "transcribe" | "analyze" | "finish";
  session: string | null;
  title: string;
  status: "running" | "done" | "error";
  stage: string;
  done: number;
  total: number;
  summary: string;
  error: string | null;
  detail: string | null;
}

export interface Live {
  session: string;
  elapsed: number;
  levels: Partial<Record<Channel, number>>;
  devices: Partial<Record<Channel, string>>;
  segment_seconds: number;
  mic_peak: number;
  error: boolean;
}

export interface LiveEvent {
  job: Job | null;
  live: Live | null;
  from: number;
  lines: Line[];
}

export class ApiError extends Error {
  constructor(
    public code: string,
    public detail = "",
  ) {
    super(code);
  }
}

async function fail(response: Response): Promise<never> {
  let code = "unexpected";
  let detail = "";
  try {
    const body = await response.json();
    code = body.detail?.code ?? code;
    detail = body.detail?.detail ?? "";
  } catch {
    // not JSON: keep the general message
  }
  throw new ApiError(code, detail);
}

async function send(path: string, init?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, init);
  } catch {
    throw new ApiError("network");
  }
  return response.ok ? response : fail(response);
}

const json = (method: string, body?: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: body === undefined ? undefined : JSON.stringify(body),
});

const get = async <T>(path: string): Promise<T> => (await send(path)).json();
const id = encodeURIComponent;

export interface Options {
  template: string;
  terms: string;
}

export const api = {
  status: () => get<Status>("/status"),
  health: () => get<Health>("/health"),
  settings: async (changes: Record<string, string>): Promise<Status> =>
    (await send("/settings", json("PATCH", changes))).json(),
  devices: () => get<{ microphones: string[]; default: string | null }>("/devices"),
  meetings: () => get<MeetingRow[]>("/meetings"),
  meeting: (name: string) => get<Meeting>(`/meetings/${id(name)}`),
  waveform: (name: string) => get<Waveform>(`/meetings/${id(name)}/waveform`),
  audioUrl: (name: string) => `/api/meetings/${id(name)}/audio`,
  exportUrl: (name: string, kind: string) => `/api/meetings/${id(name)}/export/${kind}`,
  editMeeting: (name: string, changes: { title?: string; tags?: string[]; date?: string }) =>
    send(`/meetings/${id(name)}`, json("PATCH", changes)),
  deleteMeeting: (name: string) => send(`/meetings/${id(name)}`, { method: "DELETE" }),
  analyze: (name: string, template: string, force: boolean) =>
    send(`/meetings/${id(name)}/analyze`, json("POST", { template, force })),
  tasks: () => get<Task[]>("/tasks"),
  addTask: (task: Partial<Task>) => send("/tasks", json("POST", task)),
  editTask: (task: number, changes: Partial<Task>) => send(`/tasks/${task}`, json("PATCH", changes)),
  deleteTask: (task: number) => send(`/tasks/${task}`, { method: "DELETE" }),
  restoreTask: (task: number) => send(`/tasks/${task}/restore`, { method: "POST" }),
  startRecording: (options: Options) => send("/recording", json("POST", { ...options, consent: true })),
  stopRecording: async (): Promise<Job> =>
    (await (await send("/recording/stop", { method: "POST" })).json()).job,

  upload: async (file: File, options: Options & { date: string }): Promise<Job> => {
    const query = new URLSearchParams({ filename: file.name, ...options });
    const response = await send(`/uploads?${query}`, { method: "POST", body: file });
    return (await response.json()).job;
  },

  /** Calls `onText` with the whole answer so far, as it grows. */
  chat: async (
    name: string,
    question: string,
    history: { role: string; content: string }[],
    onText: (text: string) => void,
  ): Promise<void> => {
    const response = await send(`/meetings/${id(name)}/chat`, json("POST", { question, history }));
    const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();
    let text = "";
    for (;;) {
      const { done, value } = await reader.read();
      if (done) return;
      text += value;
      onText(text);
    }
  },
};
