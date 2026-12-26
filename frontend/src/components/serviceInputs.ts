import type { components } from "../api/hub-schema";

type ServiceInputs = components["schemas"]["ServiceInputs"];
type Level = NonNullable<ServiceInputs["places_source"]>;
export type Field = keyof ServiceInputs;

/** Levels of the source ladder, from the most to the least reliable (OQ-42). */
export const LEVELS: readonly Level[] = ["facility_data", "declared", "regulatory", "expert"];

/** The form's text values as the request of an edit; an empty field is `null` (left out). */
export function serviceInputs(values: Record<string, string>): ServiceInputs {
  const number = (k: Field) => (values[k] ? Number(values[k]) : null);
  const text = (k: Field) => (values[k] ? values[k] : null);
  const level = (k: Field) => LEVELS.find((l) => l === values[k]) ?? null;
  return {
    service_id: values.service_id ?? "",
    places: number("places"),
    places_source: level("places_source"),
    staff: number("staff"),
    staff_hours_week: number("staff_hours_week"),
    staff_source: level("staff_source"),
    opening_hours: text("opening_hours"),
    hours_source: level("hours_source"),
    declared_max_week: number("declared_max_week"),
    declared_source: level("declared_source"),
    throughput: number("throughput"),
    throughput_unit: text("throughput_unit"),
  };
}
