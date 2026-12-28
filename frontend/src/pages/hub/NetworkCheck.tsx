import { useCallback, useState } from "react";

import { unwrap } from "../../api/client";
import { hubApi, jobFinished, type HubSchemas } from "../../api/hub";
import { ErrorMessage } from "../../components/ErrorMessage";
import { JobProgress } from "../../components/JobProgress";
import { useT } from "../../i18n/context";
import { serverText } from "../../i18n/server";
import { ChecksList } from "./ChecksList";

type Record = HubSchemas["RecordOut"];

/**
 * The connectivity check that runs after an approved correction of an edge (ADR 0024): its
 * progress while the worker runs it, then its warnings. Give it `key={check.id}`.
 */
export function NetworkCheck({ check, heading: H }: { check: Record; heading: "h3" | "h4" }) {
  const { t } = useT();
  const [current, setCurrent] = useState(check);
  const [error, setError] = useState<unknown>(null);
  const id = check.id;
  const reload = useCallback(() => {
    unwrap(hubApi.GET("/hub/records/{record_id}", { params: { path: { record_id: id } } }))
      .then(setCurrent)
      .catch(setError);
  }, [id]);
  const waiting = current.job && !jobFinished(current.job);
  return (
    <div data-testid="network-check">
      <H>{t("hub.edge.check")}</H>
      <ErrorMessage error={error} />
      {waiting && current.job && <JobProgress jobId={current.job.id} onFinished={reload} />}
      {!waiting && (
        <>
          <p>{serverText(t, current.summary) || t("hub.edge.check_missing")}</p>
          {current.checks.length > 0 && <ChecksList checks={current.checks} />}
        </>
      )}
    </div>
  );
}
