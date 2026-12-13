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

const DAYS = ["mo", "tu", "we", "th", "fr", "sa", "su"] as const;

/** Days (codes `mo` … `su`) in the interface language: runs of three or more as a range. */
export function formatDays(days: readonly string[], t: Translate): string {
  const on = DAYS.map((d) => days.includes(d));
  const parts: string[] = [];
  let i = 0;
  while (i < DAYS.length) {
    if (!on[i]) {
      i += 1;
      continue;
    }
    let j = i;
    while (j + 1 < DAYS.length && on[j + 1]) j += 1;
    const name = (k: number) => t(`hours.day.${DAYS[k] ?? "mo"}` as MessageKey);
    if (j - i >= 2) parts.push(`${name(i)}–${name(j)}`);
    else for (let k = i; k <= j; k += 1) parts.push(name(k));
    i = j + 1;
  }
  return parts.join(", ");
}

/** One row per weekday of a weekly pattern (`{"mo": [["08:00", "16:00"]], …}`, OQ-39). */
export function openingDays(
  pattern: string,
  t: Translate,
): { day: string; hours: string }[] | null {
  let week: Record<string, [string, string][]>;
  try {
    week = JSON.parse(pattern) as Record<string, [string, string][]>;
  } catch {
    return null;
  }
  return DAYS.map((d) => {
    const spans = week[d] ?? [];
    return {
      day: t(`hours.day.${d}` as MessageKey),
      hours: spans.length === 0 ? t("hours.closed") : spans.map(([a, b]) => `${a}–${b}`).join(", "),
    };
  });
}
