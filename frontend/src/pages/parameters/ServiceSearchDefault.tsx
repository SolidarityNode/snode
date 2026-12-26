import { useEffect, useState } from "react";

import { api, unwrap, type Schemas } from "../../api/client";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatDateTime } from "../../components/dates";
import { WHOLE_MINUTES, wholeMinutes } from "../../components/wholeMinutes";
import { useT } from "../../i18n/context";

/**
 * The municipality's default of the minutes a person accepts to go further for a less burdened
 * facility (OQ-57, ADR 0025 stage 2; #241). Not a parameter of the model: it is stored apart
 * from the parameter set, whose version does not change.
 */
export function ServiceSearchDefault() {
  const { t, lang } = useT();
  const [current, setCurrent] = useState<Schemas["ServiceSearchDefaultOut"] | null>(null);
  const [typed, setTyped] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    unwrap(api.GET("/find-service/default")).then(setCurrent).catch(setError);
  }, []);

  const value = typed === null ? null : wholeMinutes(typed);
  const save = () => {
    if (value === null) return;
    unwrap(api.PUT("/find-service/default", { body: { extra_minutes: value } }))
      .then((d) => {
        setCurrent(d);
        setTyped(null);
        setSaved(true);
        setError(null);
      })
      .catch(setError);
  };

  return (
    <section aria-labelledby="service-search-title" data-testid="service-search">
      <h2 id="service-search-title">{t("search.title")}</h2>
      <p>{t("search.intro")}</p>
      <ErrorMessage error={error} />
      {current && (
        <p data-testid="service-search-current">
          {t("search.current", { n: current.extra_minutes })}{" "}
          {current.set_at
            ? t("search.set_by", {
                who: current.set_by ?? "—",
                when: formatDateTime(lang, current.set_at),
              })
            : t("search.not_set")}
        </p>
      )}
      {current?.can_edit && (
        <form
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            save();
          }}
        >
          <label>
            {t("search.field")}
            <input
              {...WHOLE_MINUTES}
              value={typed ?? current.extra_minutes}
              aria-invalid={typed !== null && value === null}
              aria-describedby="service-search-help"
              onChange={(e) => {
                setTyped(e.target.value);
                setSaved(false);
              }}
            />
          </label>{" "}
          <button type="submit" disabled={value === null}>
            {t("search.save")}
          </button>
          <p id="service-search-help" className="muted">
            {t("search.help")}
          </p>
        </form>
      )}
      {saved && (
        <p className="banner" role="status">
          {t("search.saved")}
        </p>
      )}
    </section>
  );
}
