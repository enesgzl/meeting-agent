import { Check, Flag } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { memo, useEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { api, type Waveform } from "../api";
import { useT } from "../i18n";
import { clock, lanePath, squeeze } from "../lib";

const HALF = 50;

/** The two voices on one time line: mine above the centre line, the others' below. */
export const Bars = memo(function Bars({ lanes, faded = false }: { lanes: Waveform; faded?: boolean }) {
  const up = lanes.audio ?? lanes.mic ?? [];
  const down = lanes.audio ?? lanes.system ?? [];
  const count = Math.max(up.length, down.length, 1);
  const color = (lane: "me" | "other") =>
    lane === "me" && !lanes.audio ? "var(--color-me)" : "var(--lane-other)";
  return (
    <svg
      viewBox={`0 ${-HALF} ${count} ${2 * HALF}`}
      preserveAspectRatio="none"
      className="absolute inset-0 size-full"
      style={{ opacity: faded ? 0.5 : 1 }}
      aria-hidden
    >
      <path d={lanePath(up, HALF - 2, 1)} fill={color("me")} />
      <path d={lanePath(down, HALF - 2, -1)} fill={color("other")} />
    </svg>
  );
});

/** The shape of a whole meeting at thumbnail size. Loaded only once it is on screen. */
export function MiniWave({ meeting }: { meeting: string }) {
  const box = useRef<HTMLSpanElement>(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const watch = new IntersectionObserver(([x]) => x?.isIntersecting && setSeen(true));
    if (box.current) watch.observe(box.current);
    return () => watch.disconnect();
  }, []);
  const { data } = useQuery({
    queryKey: ["waveform", meeting],
    queryFn: () => api.waveform(meeting),
    enabled: seen,
    staleTime: Infinity,
    retry: false,
  });
  const lanes = useMemo(
    () => data && Object.fromEntries(Object.entries(data).map(([k, v]) => [k, squeeze(v, 56)])),
    [data],
  );
  return (
    <span ref={box} className="relative block h-9 w-44" aria-hidden>
      {lanes && Object.keys(lanes).length > 0 && <Bars lanes={lanes} />}
    </span>
  );
}

export interface Pin {
  time: number;
  kind: "decision" | "task";
  text: string;
}

/** Pins stand on the console, so they are light. */
export const PIN = { task: "bg-white text-petrol", decision: "bg-[#3d6a77] text-white" };
export const PinIcon = ({ kind }: { kind: Pin["kind"] }) =>
  kind === "task" ? <Flag size={12} strokeWidth={2.5} /> : <Check size={13} strokeWidth={3} />;

interface TimelineProps {
  lanes: Waveform;
  duration: number;
  time: number;
  pins: Pin[];
  onSeek: (time: number) => void;
}

/** Seekable time line of a meeting, with decisions and tasks at the moment they were said. */
export function Timeline({ lanes, duration, time, pins, onSeek }: TimelineProps) {
  const t = useT();
  const part = duration ? Math.min(1, time / duration) : 0;

  const seekTo = (e: PointerEvent<HTMLDivElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    onSeek(Math.min(1, Math.max(0, (e.clientX - box.left) / box.width)) * duration);
  };
  const keys = (e: KeyboardEvent) => {
    const step = { ArrowLeft: -5, ArrowRight: 5, PageDown: -30, PageUp: 30 }[e.key];
    if (step === undefined && e.key !== "Home") return;
    e.preventDefault();
    onSeek(step === undefined ? 0 : Math.min(duration, Math.max(0, time + step)));
  };

  return (
    <div>
      <div className="relative h-7">
        {pins.map((pin, i) => (
          <button
            key={i}
            type="button"
            title={`${clock(pin.time)} ${pin.text}`}
            aria-label={`${pin.kind === "task" ? t.meeting.tasks : t.meeting.decisions}, ${clock(pin.time)}: ${pin.text}`}
            onClick={() => onSeek(pin.time)}
            className={`absolute bottom-0 grid h-6 w-5 -translate-x-1/2 place-items-center rounded-t-md transition-transform hover:z-10 hover:-translate-y-0.5 ${PIN[pin.kind]}`}
            style={{ left: `${(pin.time / duration) * 100}%` }}
          >
            <PinIcon kind={pin.kind} />
          </button>
        ))}
      </div>
      <div
        role="slider"
        tabIndex={0}
        aria-label={t.meeting.seek}
        aria-valuemin={0}
        aria-valuemax={Math.round(duration)}
        aria-valuenow={Math.round(time)}
        aria-valuetext={clock(time)}
        onKeyDown={keys}
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId);
          seekTo(e);
        }}
        onPointerMove={(e) => e.buttons === 1 && seekTo(e)}
        className="relative h-28 cursor-pointer touch-none rounded-sm"
      >
        <Bars lanes={lanes} faded />
        <div className="absolute inset-0" style={{ clipPath: `inset(0 ${(1 - part) * 100}% 0 0)` }}>
          <Bars lanes={lanes} />
        </div>
        <div className="absolute inset-y-0 w-0.5 -translate-x-1/2 bg-white" style={{ left: `${part * 100}%` }} />
      </div>
    </div>
  );
}
