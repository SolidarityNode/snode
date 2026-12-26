import { render } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter, Route, Routes, type InitialEntry } from "react-router";
import { vi } from "vitest";

import { SessionContext, type Session } from "../app/session";
import { I18nProvider } from "../i18n/I18nProvider";

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

type Handler = (url: string, init: { method: string; body: string | null }) => unknown;

/**
 * Stub `fetch` with a router of `METHOD path` handlers; unknown requests answer 404. A handler
 * returns a JSON body (status 200) or a full `Response`, or a promise of one (a slow answer).
 */
export function stubApi(routes: Record<string, Handler>) {
  const calls: { method: string; path: string; body: unknown }[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const request =
      input instanceof Request
        ? input
        : new Request(new URL(input instanceof URL ? input.href : input, "http://localhost"), init);
    const url = new URL(request.url, "http://localhost");
    const path = url.pathname.replace(/^\/api/, "");
    const body = request.method === "GET" ? null : await request.text();
    calls.push({ method: request.method, path, body: body ? (JSON.parse(body) as unknown) : null });
    for (const [key, handler] of Object.entries(routes)) {
      const [method, pattern] = key.split(" ");
      if (
        method === request.method &&
        pattern !== undefined &&
        new RegExp(`^${pattern}$`).test(path)
      ) {
        const result = await handler(path, { method: request.method, body });
        return result instanceof Response ? result : jsonResponse(result);
      }
    }
    return jsonResponse({ detail: "not found" }, 404);
  });
  vi.stubGlobal("fetch", fetchMock);
  return { calls, fetchMock };
}

export const SESSION: Session = {
  config: {
    deployment_mode: "municipality",
    basemap: "blank",
    app_env: "test",
    version: "0.0.1",
    git_commit: "abc",
    diagnostic_label: "Diagnostic model: not a research result",
    model_id: "paper1-service-gap",
    model_version: "0.1.0",
    model_diagnostic: false,
    scenario_model_id: "diagnostic-v0",
    scenario_model_version: "0.3.2",
    scenario_model_diagnostic: true,
    docs_url: "https://solidaritynode.github.io/snode/dev/",
  },
  user: {
    id: 1,
    name: "analyst",
    email: "analyst@example.invalid",
    role: "analyst",
    active: true,
    language: null,
  },
  activeDataVersion: null,
  loading: false,
  requestSignIn: () => Promise.resolve(0),
  signInWithCode: () => Promise.resolve(),
  signInWithLink: () => Promise.resolve(),
  updateProfile: () => Promise.resolve(),
  chooseLanguage: () => undefined,
  logout: () => Promise.resolve(),
  refreshDataVersion: () => Promise.resolve(),
};

export function renderWithSession(
  element: ReactNode,
  {
    path = "/",
    route = "/",
    session = {},
  }: { path?: InitialEntry; route?: string; session?: Partial<Session> } = {},
) {
  return render(
    <I18nProvider>
      <SessionContext.Provider value={{ ...SESSION, ...session }}>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path={route} element={element} />
          </Routes>
        </MemoryRouter>
      </SessionContext.Provider>
    </I18nProvider>,
  );
}
