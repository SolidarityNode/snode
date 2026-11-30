/** A value for display (an em dash when empty). */
export function show(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  return typeof value === "string" ? value : JSON.stringify(value);
}

/** The value of a changed field, for example `services.S-SD.throughput` or `location`. */
export function fieldValue(
  state: Record<string, unknown> | null | undefined,
  field: string,
): string {
  if (!state) return "—";
  if (field === "location") return show(state._xy);
  const parts = field.replace(/ \((added|removed)\)$/, "").split(".");
  let value: unknown = state;
  for (const part of parts) {
    value =
      value && typeof value === "object" ? (value as Record<string, unknown>)[part] : undefined;
  }
  return show(value);
}
