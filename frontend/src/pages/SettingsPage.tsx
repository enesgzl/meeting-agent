import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleAlert, CircleCheck } from "lucide-react";
import type { ReactNode } from "react";
import { api, type Status } from "../api";
import { Logo } from "../components/Logo";
import { Page, PanelHead, useFail, useToast } from "../components/ui";
import { texts, useT } from "../i18n";

const RECOMMENDED = "large-v3-turbo";

function Section({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <section className="grid gap-x-10 gap-y-4 px-6 py-6 md:grid-cols-[1fr_1.7fr]">
      <div>
        <h2>{label}</h2>
        {hint && <p className="mt-1 text-sm text-muted">{hint}</p>}
      </div>
      <div className="min-w-0 space-y-3">{children}</div>
    </section>
  );
}

function State({ label, ok, text }: { label: string; ok: boolean; text: string }) {
  return (
    <li className="flex items-start gap-3 px-5 py-3.5">
      {ok ? (
        <CircleCheck size={19} className="mt-0.5 shrink-0 text-other" />
      ) : (
        <CircleAlert size={19} className="mt-0.5 shrink-0 text-me-ink" />
      )}
      <span className="min-w-0">
        <span className="block font-medium break-words">{label}</span>
        <span className={`block text-sm ${ok ? "text-muted" : "text-me-ink"}`}>{text}</span>
      </span>
    </li>
  );
}

export function SettingsPage({ status }: { status?: Status }) {
  const t = useT();
  const toast = useToast();
  const fail = useFail();
  const queries = useQueryClient();
  const health = useQuery({ queryKey: ["health"], queryFn: api.health, refetchInterval: 20_000 }).data;
  const save = useMutation({
    mutationFn: api.settings,
    onSuccess: (data) => {
      queries.setQueryData(["status"], data);
      void queries.invalidateQueries({ queryKey: ["health"] });
      void queries.invalidateQueries({ queryKey: ["meetings"] }); // untitled ones are named per language
      toast({ text: texts[data.language].settings.saved });
    },
    onError: fail,
  });
  if (!status) return <Page title={t.settings.title}>{t.loading}</Page>;

  const llms = [...new Set([...(health?.llm_models ?? []), status.llm_model])];
  return (
    <Page title={t.settings.title}>
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_17rem]">
        <div className="panel divide-y divide-line">
          <Section label={t.settings.language}>
            <div className="inline-flex rounded-lg border border-line bg-fog p-1">
              {(["tr", "en"] as const).map((lang) => (
                <button
                  key={lang}
                  type="button"
                  lang={lang}
                  aria-pressed={status.language === lang}
                  className={`rounded-md px-4 py-1.5 font-medium transition-colors ${status.language === lang ? "bg-paper shadow-panel" : "text-muted hover:text-ink"}`}
                  onClick={() => save.mutate({ ui_language: lang })}
                >
                  {lang === "tr" ? "Türkçe" : "English"}
                </button>
              ))}
            </div>
          </Section>
          <Section label={t.settings.whisper} hint={t.settings.whisperHint}>
            <fieldset className="divide-y divide-line overflow-hidden rounded-lg border border-line">
              <legend className="sr-only">{t.settings.whisper}</legend>
              {[...status.whisper_models].reverse().map((x) => (
                <label
                  key={x}
                  className="flex cursor-pointer items-start gap-3 px-4 py-3 transition-colors hover:bg-fog has-checked:bg-other-soft has-focus-visible:outline-2 has-focus-visible:-outline-offset-2 has-focus-visible:outline-other"
                >
                  <input
                    type="radio"
                    name="whisper"
                    className="mt-1 size-4 shrink-0 accent-other-ink outline-none"
                    checked={status.whisper_model === x}
                    onChange={() => save.mutate({ whisper_model: x })}
                  />
                  <span>
                    <span className="font-semibold">{x}</span>
                    {x === RECOMMENDED && (
                      <span className="ml-2.5 rounded-md bg-petrol px-1.5 py-0.5 text-xs font-semibold text-white">
                        {t.settings.recommended}
                      </span>
                    )}
                    <span className="block text-sm text-muted">{t.settings.whisperNotes[x]}</span>
                  </span>
                </label>
              ))}
            </fieldset>
          </Section>
          <Section label={t.settings.llm} hint={t.settings.llmHint}>
            <select
              className="field"
              aria-label={t.settings.llm}
              value={status.llm_model}
              onChange={(e) => save.mutate({ llm_model: e.target.value })}
            >
              {llms.map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </Section>
          <Section label={t.settings.data} hint={t.settings.privacy}>
            <p className="rounded-lg bg-fog px-3 py-2 break-all">{status.data_dir}</p>
          </Section>
        </div>
        <aside>
          <section className="panel">
            <PanelHead title={t.settings.system} />
            {health ? (
              <ul className="divide-y divide-line">
                <State label="Ollama" ok={health.ollama} text={health.ollama ? t.settings.ready : t.settings.ollamaOff} />
                <State
                  label={status.llm_model}
                  ok={health.llm_ready}
                  text={health.llm_ready ? t.settings.ready : t.settings.missing}
                />
                <State
                  label={`Whisper ${status.whisper_model}`}
                  ok={health.whisper_ready}
                  text={health.whisper_ready ? t.settings.ready : t.settings.later}
                />
              </ul>
            ) : (
              <p className="px-5 py-4 text-muted">{t.loading}</p>
            )}
          </section>
          <p className="mt-4 flex items-center gap-2.5 px-1 text-sm text-muted">
            <Logo size={22} /> {t.brand} {status.version}
          </p>
        </aside>
      </div>
    </Page>
  );
}
