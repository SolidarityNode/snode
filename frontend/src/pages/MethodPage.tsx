import { useSession } from "../app/session";
import { useT } from "../i18n/context";

/** What the platform computes today, and the next steps of the method (#171). */
const COMPUTED = [
  "service_gap",
  "study_area",
  "network",
  "scenarios",
  "travel_times",
  "uncertainty",
  "reproducibility",
] as const;

/** Steps of the method that the platform does not compute; each links to the roadmap. */
const NEXT_STEPS = ["paper1", "paper2", "paper3", "paper4"] as const;

export function MethodPage() {
  const { t, lang } = useT();
  const { config } = useSession();
  // The user guide of the running version; Greek pages live under el/.
  const docs = config?.docs_url ? `${config.docs_url}${lang === "el" ? "el/" : ""}` : null;
  return (
    <section aria-labelledby="method-title" className="method">
      <h2 id="method-title">{t("method.title")}</h2>
      <p>{t("method.intro")}</p>

      <h3>{t("method.results_title")}</h3>
      {config && (
        <p data-testid="method-model">
          {t("method.model", { model: config.model_id, version: config.model_version })}{" "}
          {config.model_diagnostic && <strong>{t("method.model_diagnostic")}</strong>}
        </p>
      )}
      {config && (
        <p data-testid="method-scenario-model">
          {t("method.scenario_model", {
            model: config.scenario_model_id,
            version: config.scenario_model_version,
          })}{" "}
          {config.scenario_model_diagnostic && <strong>{t("method.model_diagnostic")}</strong>}
        </p>
      )}

      <h3>{t("method.computed_title")}</h3>
      <ul data-testid="method-computed">
        {COMPUTED.map((key) => (
          <li key={key}>{t(`method.computed.${key}`)}</li>
        ))}
      </ul>

      <h3>{t("method.next_title")}</h3>
      <p>{t("method.next_intro")}</p>
      <ul data-testid="method-next">
        {NEXT_STEPS.map((key) => (
          <li key={key}>
            {t(`method.next.${key}`)}
            {docs && (
              <>
                {" "}
                (
                <a href={`${docs}roadmap/`} target="_blank" rel="noreferrer">
                  {t("method.roadmap")}
                </a>
                )
              </>
            )}
          </li>
        ))}
      </ul>

      {docs && (
        <>
          <h3>{t("method.more_title")}</h3>
          <ul>
            <li>
              <a
                href={`${docs}concepts/#the-method-behind-the-results`}
                target="_blank"
                rel="noreferrer"
              >
                {t("method.more_concepts")}
              </a>
            </li>
            <li>
              <a
                href={`${config?.docs_url ?? ""}specs/method-status/`}
                target="_blank"
                rel="noreferrer"
              >
                {t("method.more_overview")}
              </a>
            </li>
          </ul>
        </>
      )}
    </section>
  );
}
