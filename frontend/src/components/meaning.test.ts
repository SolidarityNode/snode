import { describe, expect, it } from "vitest";

import { format, type Lang, type Translate } from "../i18n/context";
import el from "../i18n/el.json";
import en from "../i18n/en.json";
import { meaningOf, whoTravels, type MeaningContext } from "./meaning";

const T: Record<Lang, Translate> = {
  en: (key, vars) => format(en[key], vars),
  el: (key, vars) => format(el[key], vars),
};
const CONTEXT: MeaningContext = {
  indicator: "service_gap_no_car",
  group: "G-OLD",
  groupName: "Ηλικιωμένοι",
  serviceName: "Κοινωνική υπηρεσία",
  serviceUnit: "appointment",
  travels: "clients",
};
const say = (lang: Lang, value: number | null, extra: Partial<MeaningContext> = {}) =>
  meaningOf(T[lang], lang, { ...CONTEXT, ...extra }, "A5", value);

describe("a value in words (#267)", () => {
  it("reads as the phrasebook says, in Greek", () => {
    expect(say("el", 4.44)).toEqual({
      text: "Σε μια συνηθισμένη εβδομάδα, περίπου 4 ραντεβού για «Κοινωνική υπηρεσία» που θα ζητούσαν οι κάτοικοι της χωρικής μονάδας A5 στην ομάδα «Ηλικιωμένοι» χωρίς αυτοκίνητο δεν καλύπτονται από τις δομές που μπορούν να φτάσουν.",
      unitNote:
        "Είναι ραντεβού για όλη τη χωρική μονάδα, όχι για κάθε άνθρωπο. Ένα ραντεβού είναι μία επίσκεψη στη δομή.",
    });
    expect(say("el", 1.2, { indicator: "supply", group: "ALL", serviceUnit: "hour" })?.text).toBe(
      "Σε μια συνηθισμένη εβδομάδα, περίπου 1 ώρα για «Κοινωνική υπηρεσία» μπορεί να καλυφθεί για τους κατοίκους της χωρικής μονάδας A5 από τις δομές που μπορούν να φτάσουν.",
    );
  });

  it.each([
    [0, "most likely no demand"],
    [0.004, "most likely no demand"],
    [0.3, "less than 1 appointment"],
    [0.6, "about 1 appointment for"],
    [1.6, "about 2 appointments"],
    [1234.4, "about 1,234 appointments"],
  ])("rounds %s to “%s”", (value, words) => {
    expect(say("en", value)?.text).toContain(words);
  });

  it("has a sentence with every name filled in for each Paper 1 indicator, in both languages", () => {
    for (const lang of ["en", "el"] as const) {
      for (const indicator of [
        "estimated_demand",
        "supply",
        "service_gap",
        "service_gap_ratio",
        "service_gap_car",
        "service_gap_no_car",
        "accessibility_walk",
        "accessibility_car",
        "accessibility_staff",
      ]) {
        for (const value of [0, 0.3, 1, 7]) {
          for (const serviceUnit of ["appointment", "hour", "visit"]) {
            const text = say(lang, value, { indicator, serviceUnit })?.text ?? "";
            expect(text, `${lang} ${indicator} ${String(value)}`).toContain("A5");
            expect(text).not.toMatch(/[{}]/);
          }
        }
      }
    }
  });

  it("says nothing without a value, and for the diagnostic indicators", () => {
    expect(say("en", null)).toBeNull();
    expect(say("en", 30, { indicator: "travel_time_walk_min" })).toBeNull();
  });

  it("reads who travels from the run's own indicators", () => {
    const rows = [
      { service_id: "S-HC", indicator: "accessibility_staff" },
      { service_id: "S-SD", indicator: "accessibility_walk" },
    ];
    expect(whoTravels(rows, "S-HC")).toBe("staff");
    expect(whoTravels(rows, "S-SD")).toBe("clients");
    expect(whoTravels(rows, "S-X")).toBe("unknown");
  });
});
