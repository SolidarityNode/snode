import { createContext, useContext } from "react";

import type { Schemas } from "../api/client";
import type { Lang } from "../i18n/context";

export interface Session {
  config: Schemas["AppConfigOut"] | null;
  user: Schemas["UserOut"] | null;
  activeDataVersion: Schemas["DataVersionOut"] | null;
  loading: boolean;
  /**
   * Ask for a sign-in email (link and code); the same answer for every address (ADR 0023).
   * Resolves to the seconds before asking again can send a new e-mail.
   */
  requestSignIn: (email: string) => Promise<number>;
  signInWithCode: (email: string, code: string) => Promise<void>;
  signInWithLink: (token: string) => Promise<void>;
  /** Change one's own name or interface language. */
  updateProfile: (patch: Schemas["ProfilePatch"]) => Promise<void>;
  /** Change the interface language; kept in the profile of the signed-in user (sign-in emails). */
  chooseLanguage: (lang: Lang) => void;
  logout: () => Promise<void>;
  refreshDataVersion: () => Promise<void>;
}

export const SessionContext = createContext<Session>({
  config: null,
  user: null,
  activeDataVersion: null,
  loading: true,
  requestSignIn: () => Promise.resolve(0),
  signInWithCode: () => Promise.resolve(),
  signInWithLink: () => Promise.resolve(),
  updateProfile: () => Promise.resolve(),
  chooseLanguage: () => undefined,
  logout: () => Promise.resolve(),
  refreshDataVersion: () => Promise.resolve(),
});

export function useSession(): Session {
  return useContext(SessionContext);
}

export function canEdit(user: Schemas["UserOut"] | null): boolean {
  return user?.role === "admin" || user?.role === "analyst";
}
