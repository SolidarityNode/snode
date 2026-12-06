import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";

import { ApiError } from "../api/client";
import { useSession } from "../app/session";
import { ErrorMessage } from "../components/ErrorMessage";
import { useT } from "../i18n/context";
import { waitMessage } from "./signInWait";

/**
 * Opened by the link of a sign-in email (`/sign-in#<token>`). It never signs in by itself: the
 * user presses Sign in, so mail scanners that open every link cannot use it up (ADR 0023). The
 * token is in the part after `#`, which browsers never send to a server.
 */
export function SignInLinkPage() {
  const { t } = useT();
  const { signInWithLink } = useSession();
  const navigate = useNavigate();
  const { hash } = useLocation();
  const token = hash.replace(/^#/, "");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function signIn() {
    setBusy(true);
    setError(null);
    try {
      await signInWithLink(token);
      void navigate("/", { replace: true });
    } catch (err) {
      const throttled = err instanceof ApiError && err.status === 429;
      setError(new Error(throttled ? waitMessage(t, err) : t("login.link_failed")));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="link-title" className="narrow">
      <h2 id="link-title">{t("login.title")}</h2>
      {token ? (
        <>
          <p>{t("login.link_intro")}</p>
          <button type="button" disabled={busy} onClick={() => void signIn()}>
            {t("login.submit")}
          </button>
        </>
      ) : (
        <p>{t("login.link_missing")}</p>
      )}
      <ErrorMessage error={error} />
      <p>
        <Link to="/login">{t("login.ask_new")}</Link>
      </p>
    </section>
  );
}
