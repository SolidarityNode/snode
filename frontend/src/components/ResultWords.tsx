import { useT } from "../i18n/context";
import type { Meaning } from "./meaning";

export interface WordsItem {
  label?: string;
  meaning: Meaning | null;
}

/**
 * The sentences of one spatial unit's values, each after its label (for example "A"), then once
 * what the unit of measure is (#267). Shows nothing when no value has a sentence.
 */
export function ResultWords({ items }: { items: WordsItem[] }) {
  const { t } = useT();
  const shown = items.flatMap(({ label, meaning }) => (meaning ? [{ label, ...meaning }] : []));
  if (shown.length === 0) return null;
  const unitNote = shown.find((s) => s.unitNote)?.unitNote;
  return (
    <div data-testid="meaning">
      {shown.map(({ label, text }) => (
        <p className="note" key={`${label ?? ""}${text}`}>
          {label ? t("meaning.labelled", { label, text }) : text}
        </p>
      ))}
      {unitNote && <p className="note muted">{unitNote}</p>}
    </div>
  );
}
