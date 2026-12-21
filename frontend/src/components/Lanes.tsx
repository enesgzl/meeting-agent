import { Check, Flag } from "lucide-react";
import { memo, type KeyboardEvent, type PointerEvent } from "react";
import type { Waveform } from "../api";
import { useT } from "../i18n";
import { clock, lanePath } from "../lib";

const HALF = 50;

/** The two voices on one time line: mine above the centre line, the others' below. */
export const Bars = memo(function Bars({ lanes, faded = false }: { lanes: Waveform; faded?: boolean }) {
  const up = lanes.audio ?? lanes.mic ?? [];
  const down = lanes.audio ?? lanes.system ?? [];
  const count = Math.max(up.length, down.length, 1);
  const color = (lane: "me" | "other") =>
    lanes.audio ? "var(--color-petrol-soft)" : `var(--color-${lane})`;
  return (
    <svg
      viewBox={`0 ${-HALF} ${count} ${2 * HALF}`}
      preserveAspectRatio="none"
      className="absolute inset-0 size-full"
      style={{ opacity: faded ? 0.32 : 1 }}
      aria-hidden
    >
      <path d={lanePath(up, HALF - 2, 1)} fill={color("me")} />
      <path d={lanePath(down, HALF - 2, -1)} fill={color("other")} />
    </svg>
  );
});

export interface Pin {
  time: number;
  kind: "decision" | "task";
  text: string;
}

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
            className={`absolute bottom-0 grid h-6 w-5 -translate-x-1/2 place-items-center rounded-t-md text-white transition-transform hover:z-10 hover:-translate-y-0.5 ${pin.kind === "task" ? "bg-petrol" : "bg-petrol-soft"}`}
            style={{ left: `${(pin.time / duration) * 100}%` }}
          >
            {pin.kind === "task" ? <Flag size={12} strokeWidth={2.5} /> : <Check size={13} strokeWidth={3} />}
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
        className="relative h-24 cursor-pointer touch-none"
      >
        <Bars lanes={lanes} faded />
        <div className="absolute inset-0" style={{ clipPath: `inset(0 ${(1 - part) * 100}% 0 0)` }}>
          <Bars lanes={lanes} />
        </div>
        <div className="absolute inset-y-0 w-0.5 -translate-x-1/2 bg-ink" style={{ left: `${part * 100}%` }} />
      </div>
    </div>
  );
}
