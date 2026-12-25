import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import { api, unwrap, type Schemas } from "../api/client";
import { useT, type Lang } from "../i18n/context";
import { SessionContext } from "./session";

export function SessionProvider({ children }: { children: ReactNode }) {
  const { lang, setLang } = useT();
  const [config, setConfig] = useState<Schemas["AppConfigOut"] | null>(null);
  const [user, setUser] = useState<Schemas["UserOut"] | null>(null);
  const [dv, setDv] = useState<Schemas["DataVersionOut"] | null>(null);
  const [loading, setLoading] = useState(true);
  /** A language chosen in the header while no user is known yet; null when there is none. */
  const unsavedChoice = useRef<Lang | null>(null);

  const refreshDataVersion = useCallback(async () => {
    try {
      setDv(await unwrap(api.GET("/data-versions/active")));
    } catch {
      setDv(null);
    }
  }, []);

  const updateProfile = useCallback(
    async (patch: Schemas["ProfilePatch"]) => {
      const me = await unwrap(api.PATCH("/auth/me", { body: patch }));
      setUser(me);
      if (me.language) {
        setLang(me.language);
      }
    },
    [setLang],
  );

  const chooseLanguage = useCallback(
    (next: Lang) => {
      setLang(next);
      if (user) {
        void updateProfile({ language: next }).catch(() => undefined);
      } else {
        unsavedChoice.current = next;
      }
    },
    [user, setLang, updateProfile],
  );

  /**
   * At sign-in the user's own language wins over the one chosen before it. When a page load finds
   * the user already signed in (`keepChoice`), a language chosen meanwhile is theirs: it stays and
   * is saved, as is one chosen while the data version is read (#359). The user is set last, after
   * the data version: the signed-in menu appears only when the sign-in page is about to move on,
   * so a quick click on it is not undone by that page's redirect.
   */
  const signedIn = useCallback(
    async (me: Schemas["UserOut"], { keepChoice }: { keepChoice: boolean }) => {
      if (!keepChoice) {
        unsavedChoice.current = null;
      }
      if (me.language && unsavedChoice.current === null) {
        setLang(me.language);
      }
      await refreshDataVersion();
      const chosen = unsavedChoice.current;
      unsavedChoice.current = null;
      setUser(chosen ? { ...me, language: chosen } : me);
      if (chosen && chosen !== me.language) {
        void updateProfile({ language: chosen }).catch(() => undefined);
      }
    },
    [refreshDataVersion, setLang, updateProfile],
  );

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const cfg = await unwrap(api.GET("/config"));
        if (!cancelled) setConfig(cfg);
      } catch {
        /* backend down: pages show their own errors */
      }
      try {
        const me = await unwrap(api.GET("/auth/me"));
        if (!cancelled) {
          await signedIn(me, { keepChoice: true });
        }
      } catch {
        if (!cancelled) setUser(null);
      }
      if (!cancelled) setLoading(false);
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [signedIn]);

  const requestSignIn = useCallback(
    async (email: string) => {
      const sent = await unwrap(api.POST("/auth/request", { body: { email, language: lang } }));
      return sent.resend_seconds;
    },
    [lang],
  );

  const signInWithCode = useCallback(
    async (email: string, code: string) => {
      const me = await unwrap(api.POST("/auth/code", { body: { email, code } }));
      await signedIn(me, { keepChoice: false });
    },
    [signedIn],
  );

  const signInWithLink = useCallback(
    async (token: string) => {
      const me = await unwrap(api.POST("/auth/link", { body: { token } }));
      await signedIn(me, { keepChoice: false });
    },
    [signedIn],
  );

  const logout = useCallback(async () => {
    await api.POST("/auth/logout");
    setUser(null);
    setDv(null);
  }, []);

  const value = useMemo(
    () => ({
      config,
      user,
      activeDataVersion: dv,
      loading,
      requestSignIn,
      signInWithCode,
      signInWithLink,
      updateProfile,
      chooseLanguage,
      logout,
      refreshDataVersion,
    }),
    [
      config,
      user,
      dv,
      loading,
      requestSignIn,
      signInWithCode,
      signInWithLink,
      updateProfile,
      chooseLanguage,
      logout,
      refreshDataVersion,
    ],
  );
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}
