import { describe, expect, it } from "vitest";

import { format, type MessageKey } from "./context";
import el from "./el.json";
import en from "./en.json";
import { formatDays, formatOpeningHours, openingDays } from "./openingHours";

const tr =
  (catalog: Record<string, string>) => (key: MessageKey, vars?: Record<string, string | number>) =>
    format(catalog[key] ?? key, vars);

describe("opening hours in the interface language (#258)", () => {
  const cases: [string, string, string][] = [
    ["Mo-Fr 08:00-16:00", "Mon–Fri 08:00–16:00", "Δευ–Παρ 08:00–16:00"],
    ["Mo-Sa 08:00-20:00", "Mon–Sat 08:00–20:00", "Δευ–Σάβ 08:00–20:00"],
    [
      "Mo-Fr 08:00-16:00; Sa 09:00-13:00",
      "Mon–Fri 08:00–16:00; Sat 09:00–13:00",
      "Δευ–Παρ 08:00–16:00 · Σάβ 09:00–13:00",
    ],
    [
      "Mo,We 08:00-12:00,17:00-20:00; Sa-Su off",
      "Mon, Wed 08:00–12:00, 17:00–20:00; Sat–Sun closed",
      "Δευ, Τετ 08:00–12:00, 17:00–20:00 · Σάβ–Κυρ κλειστά",
    ],
  ];
  it.each(cases)("writes %s in English and Greek", (text, english, greek) => {
    expect(formatOpeningHours(text, tr(en))).toBe(english);
    expect(formatOpeningHours(text, tr(el))).toBe(greek);
  });

  it.each(["Mon-Fri 08:00-16:00", "by appointment", "Mo-Fr 8-16", ""])(
    "shows %j as written when it is not in the canonical form",
    (text) => {
      expect(formatOpeningHours(text, tr(el))).toBe(text);
    },
  );
});

describe("days of public transport and opening days of a facility (#64)", () => {
  it("writes runs of three or more days as a range", () => {
    expect(formatDays(["mo", "tu", "we", "th", "fr", "sa"], tr(en))).toBe("Mon–Sat");
    expect(formatDays(["mo", "we", "fr"], tr(en))).toBe("Mon, Wed, Fri");
    expect(formatDays(["mo", "we", "fr"], tr(el))).toBe("Δευ, Τετ, Παρ");
    expect(formatDays(["sa", "su"], tr(en))).toBe("Sat, Sun");
  });

  it("gives one row per weekday, closed days included", () => {
    const pattern = JSON.stringify({ mo: [["08:00", "16:00"]], sa: [["09:00", "13:00"]] });
    const rows = openingDays(pattern, tr(en));
    expect(rows).toHaveLength(7);
    expect(rows?.[0]).toEqual({ day: "Mon", hours: "08:00–16:00" });
    expect(rows?.[1]).toEqual({ day: "Tue", hours: "closed" });
    expect(rows?.[5]).toEqual({ day: "Sat", hours: "09:00–13:00" });
    expect(openingDays("not json", tr(en))).toBeNull();
  });
});
