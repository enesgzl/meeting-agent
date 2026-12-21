import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { api, type Status } from "../api";
import { Notice, Page, useFail, useToast } from "../components/ui";
import { texts, useT } from "../i18n";

function Row({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <div className="grid gap-3 py-6 sm:grid-cols-[1fr_1.4fr] sm:gap-8">
      <div>
        <h2 className="text-lg">{label}</h2>
        {hint && <p className="mt-1 text-sm text-muted">{hint}</p>}
      </div>
      <div className="min-w-0 space-y-3">{children}</div>
    </div>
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
      <div className="max-w-3xl divide-y divide-line rounded-xl bg-paper px-6 sm:px-8">
        <Row label={t.settings.language}>
          <div className="flex gap-2">
            {(["tr", "en"] as const).map((lang) => (
              <button
                key={lang}
                type="button"
                lang={lang}
                aria-pressed={status.language === lang}
                className={status.language === lang ? "btn-main" : "btn-plain"}
                onClick={() => save.mutate({ ui_language: lang })}
              >
                {lang === "tr" ? "Türkçe" : "English"}
              </button>
            ))}
          </div>
        </Row>
        <Row label={t.settings.whisper} hint={t.settings.whisperHint}>
          <select
            className="field"
            aria-label={t.settings.whisper}
            value={status.whisper_model}
            onChange={(e) => save.mutate({ whisper_model: e.target.value })}
          >
            {status.whisper_models.map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
          {health && !health.whisper_ready && <Notice>{t.settings.whisperDownload}</Notice>}
        </Row>
        <Row label={t.settings.llm} hint={t.settings.llmHint}>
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
          {health && !health.ollama && <Notice>{t.settings.ollamaOff}</Notice>}
        </Row>
        <Row label={t.settings.data} hint={t.settings.privacy}>
          <p className="break-all">{status.data_dir}</p>
        </Row>
      </div>
      <p className="mt-6 text-sm text-muted">Meeting Agent {status.version}</p>
    </Page>
  );
}
