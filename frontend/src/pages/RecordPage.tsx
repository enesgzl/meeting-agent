import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Headphones, Mic, Square, UsersRound } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { api, type Status } from "../api";
import { Bars } from "../components/Lanes";
import { MeetingOptions } from "../components/MeetingOptions";
import { Notice, Page, PanelHead, Voice, useFail } from "../components/ui";
import { useT } from "../i18n";
import { clock } from "../lib";
import { useLive } from "../live";

export function RecordPage({ status }: { status?: Status }) {
  const { live } = useLive();
  return live ? <Recording /> : <Setup status={status} />;
}

const TIP_ICONS = [Headphones, Mic, UsersRound];
/** Both lanes before anyone speaks. */
const IDLE = { mic: Array<number>(90).fill(0.045), system: Array<number>(90).fill(0.045) };

function Setup({ status }: { status?: Status }) {
  const t = useT();
  const fail = useFail();
  const queries = useQueryClient();
  const [options, setOptions] = useState({ template: "general", terms: "" });
  const [consent, setConsent] = useState(false);
  const devices = useQuery({ queryKey: ["devices"], queryFn: api.devices, staleTime: 0 });
  const start = useMutation({ mutationFn: () => api.startRecording(options), onError: fail });
  const mic = useMutation({
    mutationFn: (mic_device: string) => api.settings({ mic_device }),
    onSuccess: (data) => queries.setQueryData(["status"], data),
    onError: fail,
  });

  return (
    <Page title={t.record.title} lead={t.record.lead}>
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <form
          className="panel space-y-6 p-6"
          onSubmit={(e) => {
            e.preventDefault();
            start.mutate();
          }}
        >
          <label className="block">
            <span className="mb-2 block font-semibold">{t.options.mic}</span>
            <select
              className="field"
              value={status?.mic_device ?? ""}
              onChange={(e) => mic.mutate(e.target.value)}
            >
              <option value="">
                {t.options.micDefault}
                {devices.data?.default ? ` (${devices.data.default})` : ""}
              </option>
              {devices.data?.microphones.map((x) => <option key={x}>{x}</option>)}
            </select>
          </label>
          <MeetingOptions value={options} onChange={setOptions} />
          <label className="flex items-start gap-3 border-t border-line pt-6">
            <input
              type="checkbox"
              className="mt-1 size-4.5 accent-petrol"
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
            />
            {t.record.consent}
          </label>
          <button className="btn-stop min-h-12 w-full px-6 text-lg sm:w-auto" disabled={!consent || start.isPending}>
            <Mic size={20} /> {t.record.start}
          </button>
        </form>
        <aside className="space-y-6">
          <div className="console px-6 py-5 text-sm">
            <p>
              <Voice channel="mic" /> <span className="text-white/75">{t.record.yours}</span>
            </p>
            <div className="relative my-1 h-20" aria-hidden>
              <Bars lanes={IDLE} />
            </div>
            <p>
              <Voice channel="system" /> <span className="text-white/75">{t.record.theirs}</span>
            </p>
          </div>
          <section className="panel">
            <PanelHead title={t.record.tipsTitle} />
            <ul className="space-y-4 px-5 py-5">
              {t.record.tips.map((x, i) => {
                const Icon = TIP_ICONS[i]!;
                return (
                  <li key={x} className="flex gap-3">
                    <Icon size={20} strokeWidth={1.8} className="mt-0.5 shrink-0 text-other" />
                    {x}
                  </li>
                );
              })}
            </ul>
          </section>
        </aside>
      </div>
    </Page>
  );
}

/** Level meters are linear; speech sits low on that scale, so lift it for the eye. */
const lift = (levels: number[]) => levels.map((x) => Math.min(1, Math.sqrt(x) * 1.25));

function Recording() {
  const t = useT();
  const fail = useFail();
  const navigate = useNavigate();
  const { live, lines, levels } = useLive();
  const stop = useMutation({
    mutationFn: api.stopRecording,
    onSuccess: (job) => navigate(`/meetings/${encodeURIComponent(job.session!)}`),
    onError: fail,
  });
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" });
  }, [lines.length]);
  if (!live) return null;

  // Once the mic has been heard it works: being silent later only means listening.
  const loudest = Math.max(live.mic_peak, ...levels.mic);
  const warning = live.elapsed < 10 ? null : loudest < 0.003 ? t.record.silentMic : loudest < 0.02 ? t.record.quietMic : null;

  return (
    <>
      <section className="console px-5 py-6 sm:px-8">
        <header className="flex flex-wrap items-center justify-between gap-4">
          <h1 className="flex items-center gap-3.5 text-2xl">
            <span className="rec-dot size-3.5 rounded-full bg-[#ff6b4f]" />
            {t.record.live}
          </h1>
          <time className="num text-4xl font-semibold sm:order-last sm:w-full sm:pt-2 sm:text-5xl">{clock(live.elapsed)}</time>
          <button className="btn-stop min-h-12 px-6 max-sm:w-full" disabled={stop.isPending} onClick={() => stop.mutate()}>
            <Square size={16} fill="currentColor" /> {t.record.stop}
          </button>
        </header>
        <p className="mt-6 text-sm">
          <Voice channel="mic" /> <span className="text-white/65">{live.devices.mic}</span>
        </p>
        <div className="relative my-2 h-40" aria-hidden>
          <Bars lanes={{ mic: lift(levels.mic), system: lift(levels.system) }} />
        </div>
        <p className="text-sm">
          <Voice channel="system" /> <span className="text-white/65">{live.devices.system}</span>
        </p>
      </section>
      {warning && (
        <div className="mt-4">
          <Notice>{warning}</Notice>
        </div>
      )}
      <section className="panel mt-6" aria-live="polite">
        <PanelHead title={t.meeting.transcript}>
          <span className="text-sm text-muted">{t.record.leave}</span>
        </PanelHead>
        <div className="px-5 py-5">
        {lines.length === 0 && <p className="text-muted">{t.record.waiting(Math.round(live.segment_seconds) + 5)}</p>}
        <ul className="max-w-[80ch] space-y-3">
          {[...lines]
            .sort((a, b) => a.start - b.start)
            .map((x) => (
              <li key={`${x.channel}${x.start}`} className="grid grid-cols-[3.5rem_1fr] gap-3">
                <time className="num text-sm text-muted">{clock(x.start)}</time>
                <span>
                  <Voice channel={x.channel} speaker={x.speaker} /> {x.text}
                </span>
              </li>
            ))}
        </ul>
        <div ref={end} />
        </div>
      </section>
    </>
  );
}
