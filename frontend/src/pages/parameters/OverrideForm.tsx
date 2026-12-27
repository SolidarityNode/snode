import { useEffect, useRef, useState, type ReactNode } from "react";

import { api, unwrap } from "../../api/client";
import { label } from "../../components/labels";
import { useT } from "../../i18n/context";
import { WAYS, amount, formRow, type Cells, type Info, type Way } from "./words";

/** What the number fields take: a plain number, with a point or a comma. */
export const NUMBER_PATTERN = "\\s*-?\\d+([.,]\\d+)?\\s*";
/** What the counts take: digits only, so that 1,200 is never read as 1.2. */
const COUNT_PATTERN = "\\s*\\d+\\s*";

/**
 * Change one value in plain words (maintainer, 2026-12-10): the person says how they know it,
 * never a distribution's name; the form derives the family and says the numbers in words, from
 * the median and interval the backend computes for the row as typed.
 */
export function OverrideForm({
  cells,
  info,
  title,
  scope,
  blocked = false,
  localOnly = false,
  onCancel,
  onSave,
}: {
  /** The key columns of the row to save. */
  cells: Cells;
  info: Info | undefined;
  title: string;
  /** What comes before the value: which cells a new row applies to. */
  scope?: ReactNode;
  /** The key cannot be saved as chosen; `scope` says why. */
  blocked?: boolean;
  /** The value being changed is marked as computed from operation data: the mark stays on. */
  localOnly?: boolean;
  onCancel: () => void;
  onSave: (row: Cells, fromOperation: boolean) => Promise<string[]>;
}) {
  const { t, lang } = useT();
  const share = info?.share ?? false;
  const ways = (Object.keys(WAYS) as Way[]).filter((w) =>
    w === "three"
      ? info?.families.includes("pert")
      : (info?.families.includes(WAYS[w]) ?? w === "exact"),
  );
  const [way, setWay] = useState<Way>("three");
  const [fields, setFields] = useState<Cells>({});
  const [source, setSource] = useState("");
  const [fromOperation, setFromOperation] = useState(localOnly);
  const [words, setWords] = useState<string | null>(null);
  const [problems, setProblems] = useState<string[]>([]);
  const typed = formRow(cells, way, fields, share, source);

  // The form opens above a long table: go to it, for the eye and for screen readers.
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    heading.current?.focus();
  }, []);

  const typedKey = JSON.stringify(typed);
  useEffect(() => {
    const cells = JSON.parse(typedKey) as Cells;
    const timer = window.setTimeout(() => {
      unwrap(api.POST("/parameter-set/describe", { body: { row: cells } }))
        .then((d) => {
          setWords(
            d.low === d.high
              ? t("params.says_exact", { value: amount(t, lang, d.median, info) })
              : t("params.says", {
                  median: amount(t, lang, d.median, info),
                  low: amount(t, lang, d.low, info),
                  high: amount(t, lang, d.high, info),
                }),
          );
        })
        .catch(() => {
          setWords(null);
        });
    }, 300);
    return () => {
      window.clearTimeout(timer);
    };
  }, [typedKey, t, lang, info]);

  const input = (name: string, text: string, count = false) => (
    <label key={name}>
      {text}{" "}
      <input
        inputMode={count ? "numeric" : "decimal"}
        required
        pattern={count ? COUNT_PATTERN : NUMBER_PATTERN}
        title={t(count ? "params.count_hint" : "params.number_hint")}
        value={fields[name] ?? ""}
        onChange={(e) => {
          setFields((f) => ({ ...f, [name]: e.target.value }));
        }}
      />
      {share && !count && name !== "gsd" ? " %" : ""}
    </label>
  );

  return (
    <form
      className="panel"
      data-testid="params-form"
      onSubmit={(e) => {
        e.preventDefault();
        void onSave(typed, fromOperation).then(setProblems);
      }}
    >
      <h2 ref={heading} tabIndex={-1}>
        {title}
      </h2>
      {scope}
      <fieldset>
        <legend>{t("params.how_known")}</legend>
        {ways.map((w) => (
          <label key={w}>
            <input
              type="radio"
              name="way"
              checked={way === w}
              onChange={() => {
                setWay(w);
              }}
            />{" "}
            {label(t, "params.way", w)}
          </label>
        ))}
      </fieldset>
      {way === "exact" && input("value", t("params.field_value"))}
      {way === "three" && (
        <>
          {input("low", t("params.field_low"))}
          {input("most_likely", t("params.field_most_likely"))}
          {input("high", t("params.field_high"))}
        </>
      )}
      {way === "counted" && (
        <>
          {input("count", t("params.field_count"), true)}
          {input("total", t("params.field_total"), true)}
        </>
      )}
      {way === "measured" && (
        <>
          {input("median", t("params.field_median"))}
          {input("gsd", t("params.field_factor"))}
        </>
      )}
      <p data-testid="params-words" aria-live="polite">
        {words ?? t("params.says_wait")}
      </p>
      <label>
        {t("params.field_source")}{" "}
        <input
          value={source}
          required
          onChange={(e) => {
            setSource(e.target.value);
          }}
        />
      </label>
      <label>
        <input
          type="checkbox"
          checked={fromOperation}
          onChange={(e) => {
            setFromOperation(e.target.checked);
          }}
        />{" "}
        {t("params.from_operation")}
      </label>
      <p className="muted" data-testid="params-hub-note">
        {t(fromOperation ? "params.stays_here" : "params.goes_to_hub")}
      </p>
      {problems.length > 0 && (
        <div className="banner banner--warning" role="alert">
          <ul>
            {problems.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        </div>
      )}
      <p>
        <button type="submit" disabled={blocked}>
          {t("params.save")}
        </button>{" "}
        <button type="button" onClick={onCancel}>
          {t("params.cancel")}
        </button>
      </p>
    </form>
  );
}
