import type { MessageKey, Translate } from "./context";

// Opening hours in the interface language (#258). Packages store the canonical form of the
// core parser (solidaritynode_core.model.opening_hours, OQ-39): two-letter English days,
// ranges and lists ("Mo-Fr", "Mo,We"), intervals "HH:MM-HH:MM" separated by commas, "off",
// and "; " between rules. Text in any other form is shown as written.
const DAY = /^(Mo|Tu|We|Th|Fr|Sa|Su)$/;
const INTERVAL = /^(\d{2}:\d{2})-(\d{2}:\d{2})$/;

function days(spec: string, t: Translate): string | null {
  const parts: string[] = [];
  for (const item of spec.split(",")) {
    const ends = item.split("-");
    if (ends.length > 2 || !ends.every((d) => DAY.test(d))) return null;
    parts.push(ends.map((d) => t(`hours.day.${d.toLowerCase()}` as MessageKey)).join("–"));
  }
  return parts.join(", ");
}

function times(spec: string, t: Translate): string | null {
  if (spec === "off") return t("hours.closed");
  const parts: string[] = [];
  for (const item of spec.split(",")) {
    const m = INTERVAL.exec(item);
    if (!m?.[1] || !m[2]) return null;
    parts.push(`${m[1]}–${m[2]}`);
  }
  return parts.join(", ");
}

/** The weekly opening hours `text` in the interface language, or `text` itself if not canonical. */
export function formatOpeningHours(text: string, t: Translate): string {
  const rules: string[] = [];
  for (const rule of text.split(";")) {
    const [dayPart, timePart, ...rest] = rule.trim().split(" ");
    if (!dayPart || !timePart || rest.length > 0) return text;
    const d = days(dayPart, t);
    const h = times(timePart, t);
    if (d === null || h === null) return text;
    rules.push(`${d} ${h}`);
  }
  return rules.join(t("hours.separator"));
}
