import type { HubSchemas } from "../../api/hub";
import { useT } from "../../i18n/context";

/**
 * Warns that the buffer's time limit is larger than the one the base step of a core municipality,
 * or of a neighbour with a facility in the buffer (#399), ran with, and says what to do (#368). Shows nothing when `below` is empty.
 */
export function BaseStepWarning({
  limit,
  below = [],
}: {
  limit: HubSchemas["BufferLimitOut"] | null | undefined;
  below: HubSchemas["BaseStepLimitOut"][] | undefined;
}) {
  const { t } = useT();
  if (!limit || below.length === 0) return null;
  const smaller = below.filter((b) => b.limit_min != null);
  const without = below.filter((b) => b.limit_min == null);
  const names = (rows: typeof below) => rows.map((b) => b.municipality_id).join(", ");
  return (
    <div className="banner banner--warning" role="note" data-testid="base-step-warning">
      {smaller.length > 0 && (
        <p>
          {t("hub.areas.base_limit", {
            limit: limit.limit_min,
            list: smaller
              .map((b) =>
                t("hub.areas.base_limit_item", {
                  municipality: b.municipality_id,
                  limit: b.limit_min ?? 0,
                }),
              )
              .join(", "),
            municipalities: names(smaller),
          })}
        </p>
      )}
      {without.length > 0 && (
        <p>
          {t("hub.areas.base_limit_none", {
            limit: limit.limit_min,
            municipalities: names(without),
          })}
        </p>
      )}
    </div>
  );
}
