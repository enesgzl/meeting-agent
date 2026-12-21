import { useId } from "react";
import type { Options } from "../api";
import { useT } from "../i18n";

export function TemplatePicker({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const t = useT();
  const name = useId();
  return (
    <fieldset>
      <legend className="mb-2 font-semibold">{t.options.template}</legend>
      <div className="flex flex-wrap gap-2">
        {Object.entries(t.options.templates).map(([key, label]) => (
          <label
            key={key}
            className="cursor-pointer rounded-lg border border-line px-3.5 py-1.5 font-medium transition-colors hover:border-muted/70 has-checked:border-other has-checked:bg-other-soft has-checked:text-other-ink has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-other"
          >
            <input
              type="radio"
              className="sr-only"
              name={name}
              checked={value === key}
              onChange={() => onChange(key)}
            />
            {label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export function MeetingOptions({ value, onChange }: { value: Options; onChange: (v: Options) => void }) {
  const t = useT();
  return (
    <div className="space-y-6">
      <TemplatePicker value={value.template} onChange={(template) => onChange({ ...value, template })} />
      <label className="block">
        <span className="mb-2 block font-semibold">{t.options.terms}</span>
        <input
          className="field"
          maxLength={500}
          placeholder={t.options.termsPh}
          value={value.terms}
          onChange={(e) => onChange({ ...value, terms: e.target.value })}
        />
        <span className="mt-1.5 block text-sm text-muted">{t.options.termsHint}</span>
      </label>
    </div>
  );
}
