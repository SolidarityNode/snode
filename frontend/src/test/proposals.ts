const ROW = { parameter: "t0", group_id: "G-OLD", mode: "walk", family: "pert", unit: "minutes" };

/** A submission's rows as the API gives them: a walking time limit, 30 in the package. */
export const PROPOSALS = {
  rows: [
    {
      row_no: 1,
      kind: "values" as const,
      row: { ...ROW, low: "10", most_likely: "15", high: "20", source: "Walking survey" },
      range: { median: 15, low: 11.9, high: 18.1 },
      package_row: { ...ROW, low: "20", most_likely: "30", high: "40", source: "Synthetic demo" },
      package_range: { median: 30, low: 23.8, high: 36.2 },
      hub_row: null,
      hub_range: null,
      conflict: false,
      resolution: null,
    },
  ],
  groups: [{ group_id: "G-OLD", name: "Older people" }],
  services: [{ service_id: "S-SD", name: "Social services desk" }],
  parameters: [
    {
      code: "t0",
      required: ["mode"],
      optional: ["group_id", "service_id"],
      families: ["pert"],
      share: false,
      unit: "minutes",
    },
  ],
};
