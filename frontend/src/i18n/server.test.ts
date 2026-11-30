import { describe, expect, it } from "vitest";

import catalogue from "../api/messages.json";
import el from "./el.json";
import en from "./en.json";
import { format, type MessageKey, type Translate } from "./context";
import { parseServerText, serverText } from "./server";

const greek: Translate = (key: MessageKey, vars) =>
  format((el as Record<string, string>)[key] ?? key, vars);
const english: Translate = (key: MessageKey, vars) => format(en[key], vars);
const fields = (s: string) => [...s.matchAll(/\{(\w+)(?::[^}]*)?\}/g)].map((m) => m[1]).sort();

describe("server message catalogue", () => {
  it("has an English and a Greek text for every code, with the template's fields", () => {
    for (const [code, template] of Object.entries(catalogue)) {
      const key = `server.${code}`;
      expect(en, key).toHaveProperty([key]);
      expect(el, key).toHaveProperty([key]);
      expect(fields((en as Record<string, string>)[key] ?? ""), key).toEqual(fields(template));
      expect(fields((el as Record<string, string>)[key] ?? ""), key).toEqual(fields(template));
    }
  });

  it("translates opening-hours warnings and submission sources (free-text parameters)", () => {
    const hours =
      "row 2: opening hours Mondays to Saturdays 8-2 could not be read at Mondays; they are kept " +
      "as text but not used. Write them for example as Mo-Fr 08:00-16:00; Sa 09:00-13:00 (days " +
      "Mo Tu We Th Fr Sa Su or Δε Τρ Τε Πε Πα Σα Κυ, times HH:MM-HH:MM, rules separated by ;)";
    expect(parseServerText(hours)).toEqual({
      code: "hub.import.hours_unreadable",
      params: {
        row: "2",
        value: "Mondays to Saturdays 8-2",
        part: "Mondays",
        example: "Mo-Fr 08:00-16:00; Sa 09:00-13:00",
      },
    });
    expect(serverText(greek, hours)).toMatch(/^Γραμμή 2: το ωράριο Mondays to Saturdays 8-2/);
    const source =
      "submitted by municipality M-A (installation Study area A (UAT municipal installation), " +
      "user u-a5347223, analyst)";
    expect(serverText(english, source)).toMatch(/^Submitted by municipality M-A \(installation/);
    expect(serverText(greek, source)).toMatch(/^Υποβολή του δήμου M-A/);
  });

  it("recovers the code and parameters of a server text", () => {
    expect(parseServerText("edge E02: closed or missing in data 1.1.0")).toEqual({
      code: "scenario.edge_missing_in",
      params: { edge: "E02", version: "1.1.0" },
    });
    expect(parseServerText("edge E02: cannot be closed (closable = false)")?.code).toBe(
      "scenario.edge_not_closable",
    );
    expect(parseServerText("something the server never says")).toBeNull();
  });

  it("translates errors, nested texts and labelled ids", () => {
    expect(serverText(greek, "run not found")).toBe("Η εκτέλεση δεν βρέθηκε.");
    expect(serverText(english, "run not found")).toBe("Run not found.");
    expect(
      serverText(greek, "new edge E-NEW N-A1-N-A5 (car 2 min, walk 10 min) (recorded only)"),
    ).toBe("νέο τμήμα E-NEW N-A1-N-A5 (αυτοκίνητο 2 λεπτά, πεζή 10 λεπτά) (καταγράφεται μόνο)");
    expect(serverText(greek, "package.csv: unexpected column x")).toBe(
      "package.csv: unexpected column x",
    );
  });
});
