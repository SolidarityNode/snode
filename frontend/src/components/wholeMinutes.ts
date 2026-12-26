/** The longest accepted detour: a day, as the backend checks (`extra_minutes`). */
const MAX_MINUTES = 1440;

/** Attributes of a number field for whole minutes, 0 or more. */
export const WHOLE_MINUTES = {
  type: "number",
  min: 0,
  max: MAX_MINUTES,
  step: 1,
  inputMode: "numeric",
} as const;

/** The typed whole minutes from 0 to a day, or null when it is not such a number. */
export function wholeMinutes(typed: string): number | null {
  const text = typed.trim();
  const value = Number(text);
  return /^\d+$/.test(text) && value <= MAX_MINUTES ? value : null;
}
