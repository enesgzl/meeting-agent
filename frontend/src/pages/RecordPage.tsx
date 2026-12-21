import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Mic, Square } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { api, type Status } from "../api";
import { Bars } from "../components/Lanes";
import { MeetingOptions } from "../components/MeetingOptions";
import { Notice, Page, Voice, useFail } from "../components/ui";
import { useT } from "../i18n";
import { clock } from "../lib";
import { useLive } from "../live";

export function RecordPage({ status }: { status?: Status }) {
  const { live } = useLive();
  return live ? <Recording /> : <Setup status={status} />;
}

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
      <div className="grid items-start gap-10 lg:grid-cols-[3fr_2fr]">
        <form
          className="space-y-6 rounded-xl bg-paper p-6 sm:p-8"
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
          <label className="flex items-start gap-3">
            <input
              type="checkbox"
              className="mt-1 size-4.5 accent-petrol"
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
            />
            {t.record.consent}
          </label>
          <button className="btn-stop min-h-12 px-6 text-lg" disabled={!consent || start.isPending}>
            <Mic size={20} /> {t.record.start}
          </button>
        </form>
        <aside>
          <h2 className="text-xl">{t.record.tipsTitle}</h2>
          <ul className="mt-4 space-y-3">
            {t.record.tips.map((x) => (
              <li key={x} className="border-l-3 border-me pl-4">
                {x}
              </li>
            ))}
          </ul>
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
      <header className="mb-6 flex flex-wrap items-center justify-between gap-4">
        <h1 className="flex items-center gap-4 text-3xl">
          <span className="rec-dot size-4 rounded-full bg-brick" />
          {t.record.live}
          <time className="num text-muted">{clock(live.elapsed)}</time>
        </h1>
        <button className="btn-stop min-h-12 px-6" disabled={stop.isPending} onClick={() => stop.mutate()}>
          <Square size={16} fill="currentColor" /> {t.record.stop}
        </button>
      </header>
      <section className="rounded-xl bg-paper p-6">
        <div className="flex flex-wrap justify-between gap-x-6 text-sm text-muted">
          <span>
            <Voice channel="mic" /> {live.devices.mic}
          </span>
        </div>
        <div className="relative my-2 h-36" aria-hidden>
          <Bars lanes={{ mic: lift(levels.mic), system: lift(levels.system) }} />
        </div>
        <span className="text-sm text-muted">
          <Voice channel="system" /> {live.devices.system}
        </span>
      </section>
      {warning && (
        <div className="mt-4">
          <Notice>{warning}</Notice>
        </div>
      )}
      <section className="mt-8" aria-live="polite">
        <h2 className="mb-4 text-xl">{t.meeting.transcript}</h2>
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
        <p className="mt-6 text-sm text-muted">{t.record.leave}</p>
      </section>
    </>
  );
}
