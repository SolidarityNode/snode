---
date: 2026-12-26
summary: "The facility file for the hub now also takes staff hours, a declared maximum and the source of each capacity value."
---

# Staff hours and sources in the facility file

The file with which the hub and the municipalities enter facilities has new columns about what each facility can offer in a week.

## What you can do now

- Give, for each service of a facility, the **staff hours per week**, its own **opening hours** when they differ from the facility's, and a **declared maximum per week**.
- Say **where each value comes from**: the facility's data, a statement of the municipality, regulatory data or an expert's estimate.
- See in the validation report which value is wrong and in which row.

The columns are optional, and files in the earlier form are still accepted. The number of **services delivered per week** stays a check, not a capacity. The platform runs on synthetic data, with placeholder values.

See [Hub](../user-guide/hub.md#facilities) and [Facility import](../data-processing/facility-import.md).

*Technical details: [#76](https://github.com/SolidarityNode/snode/issues/76).*
