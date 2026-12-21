import { useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import type { Channel, Job, Line, Live, LiveEvent } from "./api";

/** Level history shown while recording: 5 samples per second, the last 30 seconds. */
export const HISTORY = 150;

interface LiveState {
  job: Job | null;
  live: Live | null;
  lines: Line[];
  levels: Record<Channel, number[]>;
  connected: boolean;
}

const silent = () => ({ mic: Array<number>(HISTORY).fill(0), system: Array<number>(HISTORY).fill(0) });
const initial: LiveState = { job: null, live: null, lines: [], levels: silent(), connected: true };
const Context = createContext<LiveState>(initial);
export const useLive = () => useContext(Context);

/** One event stream for the whole app. The server owns the recording and the jobs, so a
 *  reloaded or second tab shows the same thing. */
export function LiveProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState(initial);
  const queries = useQueryClient();
  const last = useRef("");

  useEffect(() => {
    const source = new EventSource("/api/events");
    source.onmessage = (event) => {
      const data: LiveEvent = JSON.parse(event.data);
      const job = data.job;
      const key = `${job?.id} ${job?.status} ${job?.session}`;
      if (last.current && last.current !== key) {
        void queries.invalidateQueries({ queryKey: ["meetings"] });
        void queries.invalidateQueries({ queryKey: ["tasks"] });
        if (job?.session) void queries.invalidateQueries({ queryKey: ["meeting", job.session] });
      }
      last.current = key;
      setState((old) => {
        const levels = !data.live
          ? initial.levels
          : data.live.session !== old.live?.session
            ? silent()
            : {
                mic: [...old.levels.mic.slice(1), data.live.levels.mic ?? 0],
                system: [...old.levels.system.slice(1), data.live.levels.system ?? 0],
              };
        return {
          job,
          live: data.live,
          lines: data.live ? (data.from === 0 ? data.lines : [...old.lines, ...data.lines]) : [],
          levels,
          connected: true,
        };
      });
    };
    source.onerror = () => setState((old) => ({ ...old, connected: false }));
    return () => source.close();
  }, [queries]);

  return <Context.Provider value={state}>{children}</Context.Provider>;
}
