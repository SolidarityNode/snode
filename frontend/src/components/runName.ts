import type { Schemas } from "../api/client";
import type { Translate } from "../i18n/context";
import { platformText } from "../i18n/server";

/** The scenario's name, with the weight form when it is not the platform's usual one (#81). */
export function runName(
  t: Translate,
  run: Pick<Schemas["RunOut"], "scenario_name" | "w_form">,
): string {
  const name = platformText(t, run.scenario_name);
  return run.w_form === "cutoff" ? t("run.name_cutoff", { name }) : name;
}
