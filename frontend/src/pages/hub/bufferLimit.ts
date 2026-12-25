import type { HubSchemas } from "../../api/hub";
import type { Translate } from "../../i18n/context";

type BufferLimit = HubSchemas["BufferLimitOut"];

/** "limit 40 min (parameter set version 2)": the buffer's time limit and where it comes from. */
export function limitText(t: Translate, limit: BufferLimit): string {
  return t("hub.areas.limit", {
    limit: limit.limit_min,
    source: t(`hub.areas.limit_${limit.source}`, { version: limit.parameter_set_version ?? 0 }),
  });
}

/** Why the parameter set gives no limit, when it does not; otherwise an empty text. */
export function limitFallback(t: Translate, limit: BufferLimit): string {
  return limit.fallback
    ? t(`hub.areas.limit_${limit.fallback}`, { version: limit.parameter_set_version ?? 0 })
    : "";
}
