import type { ApiError } from "../api/client";
import type { Translate } from "../i18n/context";

/**
 * The message of a refused sign-in step (429), with the minutes to wait when the server says
 * them: too many requests for e-mails from this network address, or too many wrong codes.
 */
export function waitMessage(t: Translate, err: ApiError, requests = false): string {
  const minutes = err.retryAfter === null ? null : Math.max(1, Math.ceil(err.retryAfter / 60));
  if (requests) {
    return minutes === null
      ? t("login.too_many_requests")
      : t("login.too_many_requests_wait", { minutes });
  }
  return minutes === null ? t("login.throttled") : t("login.throttled_wait", { minutes });
}
