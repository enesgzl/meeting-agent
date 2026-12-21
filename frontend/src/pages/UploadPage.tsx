import { useMutation } from "@tanstack/react-query";
import { FileAudio, FileUp } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { api } from "../api";
import { MeetingOptions } from "../components/MeetingOptions";
import { JobPanel, Page, useFail } from "../components/ui";
import { useT } from "../i18n";
import { isoDay } from "../lib";
import { useLive } from "../live";

const ACCEPT = ".wav,.mp3,.m4a,.flac,.ogg,.webm,.mp4";

export function UploadPage() {
  const t = useT();
  const fail = useFail();
  const navigate = useNavigate();
  const { job } = useLive();
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [over, setOver] = useState(false);
  const [options, setOptions] = useState({ template: "general", terms: "" });
  const [date, setDate] = useState(isoDay());
  const [started, setStarted] = useState<string | null>(null);
  const upload = useMutation({
    mutationFn: (f: File) => api.upload(f, { ...options, date }),
    onSuccess: (x) => setStarted(x.id),
    onError: fail,
  });

  const running = job?.kind === "upload" && job.status === "running";
  const failed = job?.id === started && job?.status === "error";
  // follow only the upload started here; an older one is reachable from the meetings list
  useEffect(() => {
    if (running && !started) setStarted(job.id); // the page was reloaded during the job
    if (job && job.id === started && job.status !== "running" && job.session)
      navigate(`/meetings/${encodeURIComponent(job.session)}`);
  }, [job, running, started, navigate]);

  return (
    <Page title={t.upload.title} lead={t.upload.lead}>
      {(running || failed) && job && (
        <div className="mb-8">
          <JobPanel job={job} />
        </div>
      )}
      {!running && (
        <div className="grid items-stretch gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
          <div
              onDragOver={(e) => {
                e.preventDefault();
                setOver(true);
              }}
              onDragLeave={() => setOver(false)}
              onDrop={(e) => {
                e.preventDefault();
                setOver(false);
                setFile(e.dataTransfer.files[0] ?? null);
              }}
              className={`flex min-h-72 flex-col items-center justify-center gap-4 rounded-xl border-2 border-dashed p-8 text-center transition-colors ${over ? "border-other bg-other-soft" : file ? "border-other/50 bg-paper" : "border-[#c6d2d5] bg-paper"}`}
            >
              {file ? (
                <>
                  <span className="grid size-16 place-items-center rounded-full bg-other-soft text-other-ink"><FileAudio size={28} strokeWidth={1.8} /></span>
                  <p className="font-semibold break-all">
                    {file.name}
                    <span className="num block font-normal text-muted">{(file.size / 1e6).toFixed(1)} MB</span>
                  </p>
                </>
              ) : (
                <>
                  <span className="grid size-16 place-items-center rounded-full bg-other-soft text-other-ink"><FileUp size={28} strokeWidth={1.8} /></span>
                  <p className="text-lg font-semibold">{t.upload.drop}</p>
                </>
              )}
              <button type="button" className="btn-plain" onClick={() => input.current?.click()}>
                {file ? t.upload.change : t.upload.pick}
              </button>
              <input
                ref={input}
                type="file"
                accept={ACCEPT}
                className="hidden"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              />
              <p className="text-sm text-muted">{t.upload.types}</p>
            </div>
          <div className="panel space-y-6 p-6">
            <MeetingOptions value={options} onChange={setOptions} />
            <label className="block">
              <span className="mb-2 block font-semibold">{t.options.date}</span>
              <input
                type="date"
                required
                max={isoDay()}
                value={date}
                onChange={(e) => setDate(e.target.value)}
                className="field w-auto"
              />
              <span className="mt-1.5 block text-sm text-muted">{t.options.dateHint}</span>
            </label>
            <button
              type="button"
              className="btn-main min-h-12 w-full"
              disabled={!file || upload.isPending}
              onClick={() => file && upload.mutate(file)}
            >
              {upload.isPending ? t.upload.sending : t.upload.start}
            </button>
          </div>
        </div>
      )}
    </Page>
  );
}
