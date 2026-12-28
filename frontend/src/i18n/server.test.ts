import { describe, expect, it } from "vitest";

import catalogue from "../api/messages.json";
import el from "./el.json";
import en from "./en.json";
import { format, type MessageKey, type Translate } from "./context";
import { parseServerText, platformText, serverText } from "./server";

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

  it("translates the report on spatial units across a municipal boundary (OQ-58)", () => {
    const split =
      "spatial unit 90002 has residents in more than one municipality and was split at the " +
      "boundary: 90002-M-E (G-LOW 80, G-MOB 35); 90002-M-F (G-LOW 60, G-MOB 25)";
    expect(serverText(english, split)).toMatch(/^Spatial unit 90002 has residents .*G-MOB 25\)\.$/);
    expect(serverText(greek, split)).toMatch(/^Η χωρική μονάδα 90002 έχει .*G-MOB 25\)\.$/);
    const area =
      "spatial unit 90005: the boundary cuts settlement OIK-6; its residents were shared by " +
      "residential area (M-E 60 %, M-F 40 %), an estimate";
    expect(serverText(greek, area)).toMatch(/οικισμό OIK-6· .*\(M-E 60 %, M-F 40 %\)\.$/);
    const whole =
      "2 spatial unit(s) have residents on one side only of a municipal boundary that crosses " +
      "them and stay whole: 90001, 90006";
    expect(serverText(greek, whole)).toMatch(/Μένουν ολόκληρες: 90001, 90006\.$/);
  });

  it("translates the messages on the number of all residents (#309)", () => {
    const failed =
      "spatial units without the number of all residents: 2 (A1, B2). The accessibility model " +
      "needs it for every spatial unit of the data package (tables/total_population.csv)";
    expect(serverText(greek, failed)).toMatch(
      /^Χωρικές μονάδες χωρίς σύνολο κατοίκων: 2 \(A1, B2\)\. Το μοντέλο προσβασιμότητας/,
    );
    const source =
      "the spatial units have no column total_population: data packages will not give the " +
      "number of all residents, which the accessibility model needs";
    expect(serverText(greek, source)).toMatch(/^Οι χωρικές μονάδες δεν έχουν στήλη/);
  });

  it("shows the missing parameter set, also as an earlier version stored it (#406)", () => {
    const start = "data version 1.0.0 has no parameter set (parameters/ layer); ";
    const now = `${start}the accessibility model needs one`;
    expect(serverText(english, now)).toBe(now);
    expect(serverText(greek, now)).toMatch(
      /1\.0\.0 .* Το μοντέλο προσβασιμότητας το χρειάζεται\.$/,
    );
    // Stored with the wording before #406: no template matches, so it stays in English.
    const before = `${start}the Paper 1 model needs one`;
    expect(serverText(english, before)).toBe(before);
    expect(serverText(greek, before)).toBe(before);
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
    expect(serverText(greek, "new edge E-A4-F1 N-A4-N-F1 (car 5 min, walk 30 min)")).toBe(
      "νέο τμήμα δικτύου E-A4-F1 N-A4-N-F1 (αυτοκίνητο 5 λεπτά, πεζή 30 λεπτά)",
    );
    expect(serverText(greek, "edge E04 walk: 9 / 6 -> 13.5 / 9 min")).toBe(
      "τμήμα δικτύου E04, πεζή: 9 / 6 → 13.5 / 9 λεπτά",
    );
    expect(serverText(greek, "package.csv: unexpected column x")).toBe(
      "package.csv: unexpected column x",
    );
  });

  it("writes quantities with the decimal separator of the language, never ids or versions", () => {
    expect(serverText(greek, "S-HC staff 4 -> 4.8")).toBe("S-HC: προσωπικό από 4 σε 4,8");
    expect(serverText(english, "S-HC staff 4 -> 4.8")).toBe("S-HC: staff from 4 to 4.8");
    expect(serverText(greek, "DS = 0.5 (recorded only)")).toBe(
      "διαταραχή 0,5 σε κλίμακα 0–1 (καταγράφεται, δεν επηρεάζει ακόμη τα αποτελέσματα)",
    );
    expect(serverText(greek, "Same data version 1.0.0")).toBe("Ίδια έκδοση δεδομένων 1.0.0");
  });

  it("translates the texts of issue #13: names, compare labels, coverage and health", () => {
    expect(platformText(greek, "Baseline (no changes)")).toBe(
      "Υφιστάμενη κατάσταση (χωρίς αλλαγές)",
    );
    expect(platformText(greek, "Copy of Copy of Baseline (no changes)")).toBe(
      "Αντίγραφο: Αντίγραφο: Υφιστάμενη κατάσταση (χωρίς αλλαγές)",
    );
    expect(platformText(greek, "Copy of Close E02")).toBe("Αντίγραφο: Close E02");
    expect(platformText(greek, "Empty overlay on data demo-area 1.0.0.")).toBe(
      "Σενάριο χωρίς αλλαγές στα δεδομένα demo-area 1.0.0.",
    );
    expect(platformText(greek, "changeset 3")).toBe("δέσμη αλλαγών 3");
    expect(platformText(greek, "1.0.0")).toBe("1.0.0");
    // A name a user typed stays as typed, even if it reads like a server message.
    expect(platformText(greek, "run not found")).toBe("run not found");
    expect(serverText(greek, "Same data version 1.0.0")).toBe("Ίδια έκδοση δεδομένων 1.0.0");
    expect(serverText(greek, "Same scenario across data versions 1.0.0 → 1.1.0")).toBe(
      "Το ίδιο σενάριο σε διαφορετικές εκδόσεις δεδομένων 1.0.0 → 1.1.0",
    );
    expect(serverText(greek, "database unavailable")).toBe("Η βάση δεδομένων δεν είναι διαθέσιμη.");
  });
});
