import type { Schemas } from "../api/client";
import { useT } from "../i18n/context";

type Form = Schemas["RunOut"]["w_form"];

/** On every result with the plain cut-off: for comparison only (Spec 01 R10, OQ-3; #81). */
export function WeightFormNote({ form }: { form: Form }) {
  const { t } = useT();
  if (form !== "cutoff") return null;
  return (
    <p className="banner banner--warning" role="note" data-testid="weight-form">
      {t("run.weight_form_cutoff")}
    </p>
  );
}
