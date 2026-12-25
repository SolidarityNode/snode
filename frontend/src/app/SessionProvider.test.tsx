import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import { Layout } from "../components/Layout";
import type { Lang } from "../i18n/context";
import { I18nProvider } from "../i18n/I18nProvider";
import { jsonResponse, SESSION, stubApi } from "../test/utils";
import { useSession } from "./session";
import { SessionProvider } from "./SessionProvider";

const analyst = (language: Lang | null) => ({ ...SESSION.user, language });

/** An answer that comes only when the test says so. */
function delayed() {
  let answer: (body: unknown) => void = () => undefined;
  const promise = new Promise<unknown>((resolve) => {
    answer = resolve;
  });
  return { promise, answer };
}

function SignIn() {
  const { signInWithCode, signInWithLink } = useSession();
  return (
    <>
      <button type="button" onClick={() => void signInWithCode("a@example.invalid", "123456")}>
        code
      </button>
      <button type="button" onClick={() => void signInWithLink("token")}>
        link
      </button>
    </>
  );
}

function renderLayout() {
  render(
    <I18nProvider>
      <SessionProvider>
        <MemoryRouter>
          <Routes>
            <Route element={<Layout />}>
              <Route index element={<SignIn />} />
            </Route>
          </Routes>
        </MemoryRouter>
      </SessionProvider>
    </I18nProvider>,
  );
}

const languageList = () => screen.getByRole("combobox");
const savedLanguages = (calls: ReturnType<typeof stubApi>["calls"]) =>
  calls.filter((c) => c.method === "PATCH" && c.path === "/auth/me").map((c) => c.body);

describe("SessionProvider: the interface language", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it.each<Lang | null>(["en", null])(
    "keeps and saves a language chosen before /auth/me answers (account: %s)",
    async (account) => {
      const me = delayed();
      const { calls } = stubApi({
        "GET /auth/me": () => me.promise,
        "PATCH /auth/me": () => analyst("el"),
      });
      renderLayout();
      await waitFor(() => {
        expect(calls.some((c) => c.path === "/auth/me")).toBe(true);
      });
      await userEvent.selectOptions(languageList(), "el");
      expect(savedLanguages(calls)).toEqual([]);

      me.answer(analyst(account));
      expect(await screen.findByRole("button", { name: "Αποσύνδεση" })).toBeVisible();
      await waitFor(() => {
        expect(savedLanguages(calls)).toEqual([{ language: "el" }]);
      });
      expect(languageList()).toHaveValue("el");
      expect(localStorage.getItem("sn-lang")).toBe("el");
    },
  );

  it("keeps and saves a language chosen after /auth/me answered, before the page is ready", async () => {
    const version = delayed();
    const { calls } = stubApi({
      "GET /auth/me": () => analyst("en"),
      "GET /data-versions/active": () => version.promise,
      "PATCH /auth/me": () => analyst("el"),
    });
    renderLayout();
    await waitFor(() => {
      expect(calls.some((c) => c.path === "/data-versions/active")).toBe(true);
    });
    await userEvent.selectOptions(languageList(), "el");
    version.answer(jsonResponse({ detail: "none" }, 404));
    expect(await screen.findByRole("button", { name: "Αποσύνδεση" })).toBeVisible();
    await waitFor(() => {
      expect(savedLanguages(calls)).toEqual([{ language: "el" }]);
    });
    expect(languageList()).toHaveValue("el");
  });

  it("applies the account's language on load when none was chosen", async () => {
    const { calls } = stubApi({ "GET /auth/me": () => analyst("el") });
    renderLayout();
    expect(await screen.findByRole("button", { name: "Αποσύνδεση" })).toBeVisible();
    expect(savedLanguages(calls)).toEqual([]);
  });

  it.each(["code", "link"])(
    "lets the account's language win over one chosen before signing in with a %s",
    async (way) => {
      localStorage.setItem("sn-lang", "el");
      const me = delayed();
      const { calls } = stubApi({
        "GET /auth/me": () => me.promise,
        [`POST /auth/${way}`]: () => analyst("el"),
      });
      renderLayout();
      await userEvent.selectOptions(languageList(), "en"); // chosen while the session loads
      me.answer(jsonResponse({ detail: "login required" }, 401));
      await userEvent.click(screen.getByRole("button", { name: way }));
      expect(await screen.findByRole("button", { name: "Αποσύνδεση" })).toBeVisible();
      expect(languageList()).toHaveValue("el");
      expect(savedLanguages(calls)).toEqual([]);
    },
  );

  it("saves a language chosen when signed in at once", async () => {
    const { calls } = stubApi({
      "GET /auth/me": () => analyst("en"),
      "PATCH /auth/me": () => analyst("el"),
    });
    renderLayout();
    await screen.findByRole("button", { name: "Log out" });
    await userEvent.selectOptions(languageList(), "el");
    expect(await screen.findByRole("button", { name: "Αποσύνδεση" })).toBeVisible();
    expect(savedLanguages(calls)).toEqual([{ language: "el" }]);
  });
});
