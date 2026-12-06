import { useEffect, useState, type SyntheticEvent } from "react";
import { useLocation, useNavigate } from "react-router";

import { ApiError } from "../api/client";
import { useSession } from "../app/session";
import { ErrorMessage } from "../components/ErrorMessage";
import { useT } from "../i18n/context";
import { waitMessage } from "./signInWait";

/**
 * Sign-in by email (ADR 0023): the user gives their address and receives one email with a
 * link and a 6-digit code. The code is typed here; the link opens the Sign-in link page.
 */
export function LoginPage() {
  const { t } = useT();
  const { requestSignIn, signInWithCode } = useSession();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  // Seconds before Send again can send a new e-mail (the backend holds earlier ones back).
  const [wait, setWait] = useState(0);

  useEffect(() => {
    if (wait <= 0) return;
    const timer = setTimeout(() => {
      setWait(wait - 1);
    }, 1000);
    return () => {
      clearTimeout(timer);
    };
  }, [wait]);

  async function ask(e?: SyntheticEvent) {
    e?.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setWait(await requestSignIn(email.trim()));
      setSent(true);
      setCode("");
    } catch (err) {
      const throttled = err instanceof ApiError && err.status === 429;
      setError(throttled ? new Error(waitMessage(t, err, true)) : err);
    } finally {
      setBusy(false);
    }
  }

  async function submit(e: SyntheticEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await signInWithCode(email.trim(), code.trim());
      const from = (location.state as { from?: string } | null)?.from ?? "/";
      void navigate(from, { replace: true });
    } catch (err) {
      // The same generic messages whether or not the address is registered (ADR 0023).
      const throttled = err instanceof ApiError && err.status === 429;
      setError(new Error(throttled ? waitMessage(t, err) : t("login.code_failed")));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="login-title" className="narrow">
      <h2 id="login-title">{t("login.title")}</h2>
      {!sent && (
        <form onSubmit={(e) => void ask(e)}>
          <p>{t("login.intro")}</p>
          <label>
            {t("login.email")}
            <input
              name="email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => {
                setEmail(e.target.value);
              }}
              required
            />
          </label>
          <button type="submit" disabled={busy}>
            {t("login.send")}
          </button>
        </form>
      )}
      {sent && (
        <form onSubmit={(e) => void submit(e)}>
          <p role="status">{t("login.sent", { email: email.trim(), minutes: 15 })}</p>
          <label>
            {t("login.code")}
            <input
              name="code"
              inputMode="numeric"
              autoComplete="one-time-code"
              pattern="\s*[0-9]{6}\s*"
              maxLength={8}
              value={code}
              onChange={(e) => {
                setCode(e.target.value);
              }}
              required
            />
          </label>
          <button type="submit" disabled={busy}>
            {t("login.submit")}
          </button>{" "}
          <button type="button" disabled={busy || wait > 0} onClick={() => void ask()}>
            {t("login.send_again")}
          </button>{" "}
          {wait > 0 && (
            <span className="muted" data-testid="send-again-wait">
              {t("login.send_again_in", { seconds: wait })}
            </span>
          )}{" "}
          <button
            type="button"

            disabled={busy}
            onClick={() => {
              setSent(false);
              setError(null);
            }}
          >
            {t("login.other_address")}
          </button>
        </form>
      )}
      <ErrorMessage error={error} />
    </section>
  );
}
