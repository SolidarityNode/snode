import { describe, expect, it } from "vitest";
import { formatDate, formatDateTime } from "./dates";

describe("dates", () => {
  it("uses day/month/year and a 24-hour clock in both languages", () => {
    const iso = new Date(2026, 10, 30, 0, 33, 54).toISOString();
    for (const lang of ["el", "en"]) {
      expect(formatDateTime(lang, iso)).toBe("30/11/2026, 00:33");
      expect(formatDate(lang, "2026-11-29")).toBe("29/11/2026");
      expect(formatDateTime(lang, "2026-11-29")).toBe("29/11/2026");
    }
    expect(formatDateTime("el", new Date(2026, 10, 30, 13, 5).toISOString())).toBe(
      "30/11/2026, 13:05",
    );
  });

  it("shows a dash for nothing and leaves unreadable text alone", () => {
    expect(formatDate("el", null)).toBe("—");
    expect(formatDateTime("en", "")).toBe("—");
    expect(formatDateTime("en", "soon")).toBe("soon");
  });
});
