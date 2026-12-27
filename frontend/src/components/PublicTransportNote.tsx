import type { Schemas } from "../api/client";
import { useT } from "../i18n/context";

/** On a run computed without public transport: people without a car walk (Spec 01 R11; #77). */
export function PublicTransportNote({ run }: { run: Pick<Schemas["RunOut"], "diagnostics"> }) {
  const { t } = useT();
  if (run.diagnostics?.public_transport !== "no public transport data") return null;
  return (
    <p className="muted" role="note" data-testid="no-public-transport">
      {t("run.no_public_transport")}
    </p>
  );
}
