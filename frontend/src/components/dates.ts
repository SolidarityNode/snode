/**
 * One date format for the whole UI, in both languages (UAT 02, finding A3): day/month/year and
 * a 24-hour clock, in the browser's time zone.
 */

const DATE: Intl.DateTimeFormatOptions = { day: "2-digit", month: "2-digit", year: "numeric" };
const DATE_TIME: Intl.DateTimeFormatOptions = {
  ...DATE,
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
};

function locale(lang: string): string {
  return lang === "el" ? "el-GR" : "en-GB";
}

/** `2026-11-29` or an ISO timestamp → `29/11/2026`; empty → `—`; unreadable text unchanged. */
export function formatDate(lang: string, iso: string | null | undefined): string {
  if (!iso) return "—";
  const day = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  const value = day ? new Date(Number(day[1]), Number(day[2]) - 1, Number(day[3])) : new Date(iso);
  return Number.isNaN(value.getTime())
    ? iso
    : new Intl.DateTimeFormat(locale(lang), DATE).format(value);
}

/** An ISO timestamp → `29/11/2026, 23:11` (24-hour); a bare date → `29/11/2026`. */
export function formatDateTime(lang: string, iso: string | null | undefined): string {
  if (!iso) return "—";
  if (/^\d{4}-\d{2}-\d{2}$/.test(iso)) return formatDate(lang, iso);
  const value = new Date(iso);
  return Number.isNaN(value.getTime())
    ? iso
    : new Intl.DateTimeFormat(locale(lang), DATE_TIME).format(value);
}
