import { useEffect, useRef, useState } from "react";

import { label } from "../../components/labels";
import { useT } from "../../i18n/context";
import { NUMBER_PATTERN } from "./OverrideForm";
import {
  COMPONENTS,
  STAFF_MODES,
  formRow,
  serviceText,
  type Cells,
  type ServiceRow,
  type State,
} from "./words";

const NUMBERS = [
  ["low", "params.field_low"],
  ["most_likely", "params.field_most_likely"],
  ["high", "params.field_high"],
] as const;

/**
 * Change the configuration of one service in plain words (ADR 0021, `services.csv`): who
 * travels, how long a visit is and what limits how many can be served. When the staff travel and
 * the service has no time limit of the staff's trip yet, the form takes it too: the backend
 * accepts the two only together. The backend checks every row.
 */
export function ServiceForm({
  service,
  name,
  state,
  onCancel,
  onSave,
}: {
  service: ServiceRow;
  name: string;
  state: State;
  onCancel: () => void;
  onSave: (
    row: Cells,
    staffLimits: Cells[],
    note: string,
    fromOperation: boolean,
  ) => Promise<string[]>;
}) {
  const { t, lang } = useT();
  const [row, setRow] = useState<Cells>(service.effective);
  const [limits, setLimits] = useState<Record<string, Cells>>({});
  const [source, setSource] = useState("");
  // A setting marked as computed from operation data keeps its mark until a person removes it.
  const [fromOperation, setFromOperation] = useState(service.local_only);
  const [problems, setProblems] = useState<string[]>([]);
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    heading.current?.focus();
  }, []);

  const missing =
    row.who_travels === "staff"
      ? STAFF_MODES.filter(
          (mode) =>
            !state.values.some(
              (r) =>
                r.parameter === "t0_staff" &&
                r.key.service_id === service.service_id &&
                r.key.mode === mode,
            ),
        )
      : [];
  const typed = (mode: string) => Object.values(limits[mode] ?? {}).some((v) => v.trim() !== "");
  const set = (column: string, value: string) => {
    setRow((r) => ({ ...r, [column]: value }));
  };

  return (
    <form
      className="panel"
      data-testid="params-service-form"
      onSubmit={(e) => {
        e.preventDefault();
        const staffLimits = missing
          .filter(typed)
          .map((mode) =>
            formRow(
              { parameter: "t0_staff", service_id: service.service_id, mode },
              "three",
              limits[mode] ?? {},
              false,
              source,
            ),
          );
        void onSave(
          { ...row, visit_length_min: (row.visit_length_min ?? "").trim().replace(",", ".") },
          staffLimits,
          `${name}: ${source}`,
          fromOperation,
        ).then(setProblems);
      }}
    >
      <h2 ref={heading} tabIndex={-1}>
        {t("params.form_title", { what: name })}
      </h2>
      {service.package && (
        <p className="muted">
          {t("params.in_package")}: {serviceText(t, lang, service.package)}.
        </p>
      )}
      <fieldset>
        <legend>{t("params.who_question")}</legend>
        {(["residents", "staff"] as const).map((who) => (
          <label key={who} className="first-upper">
            <input
              type="radio"
              name="who"
              checked={row.who_travels === who}
              onChange={() => {
                set("who_travels", who);
              }}
            />{" "}
            {label(t, "params.who", who)}
          </label>
        ))}
      </fieldset>
      {missing.map((mode) => (
        <fieldset key={mode}>
          <legend>{t("params.staff_limit", { mode: label(t, "mode", mode) })}</legend>
          {NUMBERS.map(([column, text]) => (
            <label key={column}>
              {t(text)}{" "}
              <input
                inputMode="decimal"
                required={typed(mode)}
                pattern={NUMBER_PATTERN}
                title={t("params.number_hint")}
                value={limits[mode]?.[column] ?? ""}
                onChange={(e) => {
                  setLimits((l) => ({ ...l, [mode]: { ...l[mode], [column]: e.target.value } }));
                }}
              />
            </label>
          ))}
        </fieldset>
      ))}
      <label>
        {t("params.visit_question")}{" "}
        <input
          inputMode="decimal"
          required
          pattern={NUMBER_PATTERN}
          title={t("params.number_hint")}
          value={row.visit_length_min ?? ""}
          onChange={(e) => {
            set("visit_length_min", e.target.value);
          }}
        />
      </label>
      <fieldset className="feature-list">
        <legend>{t("params.limits_question")}</legend>
        {COMPONENTS.map((c) => (
          <label key={c} className="first-upper">
            <input
              type="checkbox"
              checked={row[`uses_${c}`] === "true"}
              onChange={(e) => {
                set(`uses_${c}`, String(e.target.checked));
              }}
            />{" "}
            {label(t, "params.component", c)}
          </label>
        ))}
      </fieldset>
      <label>
        {t("params.change_source")}{" "}
        <input
          value={source}
          required
          maxLength={300}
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
              <li key={p} className="first-upper">
                {p}
              </li>
            ))}
          </ul>
        </div>
      )}
      <p>
        <button type="submit">{t("params.save")}</button>{" "}
        <button type="button" onClick={onCancel}>
          {t("params.cancel")}
        </button>
      </p>
    </form>
  );
}
