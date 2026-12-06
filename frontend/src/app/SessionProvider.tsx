import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";

import { api, unwrap, type Schemas } from "../api/client";
import { useT } from "../i18n/context";
import { SessionContext } from "./session";

export function SessionProvider({ children }: { children: ReactNode }) {
  const { lang, setLang } = useT();
  const [config, setConfig] = useState<Schemas["AppConfigOut"] | null>(null);
  const [user, setUser] = useState<Schemas["UserOut"] | null>(null);
  const [dv, setDv] = useState<Schemas["DataVersionOut"] | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshDataVersion = useCallback(async () => {
    try {
      setDv(await unwrap(api.GET("/data-versions/active")));
    } catch {
      setDv(null);
    }
  }, []);

  /**
   * A signed-in user's own language wins over the one chosen before signing in. The user is set
   * last, after the data version: the signed-in menu appears only when the sign-in page is about
   * to move on, so a quick click on it is not undone by that page's redirect.
   */
  const signedIn = useCallback(
    async (me: Schemas["UserOut"]) => {
      if (me.language) {
        setLang(me.language);
      }
      await refreshDataVersion();
      setUser(me);
    },
    [refreshDataVersion, setLang],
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
          await signedIn(me);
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
      await signedIn(await unwrap(api.POST("/auth/code", { body: { email, code } })));
    },
    [signedIn],
  );

  const signInWithLink = useCallback(
    async (token: string) => {
      await signedIn(await unwrap(api.POST("/auth/link", { body: { token } })));
    },
    [signedIn],
  );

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
      logout,
      refreshDataVersion,
    ],
  );
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}
