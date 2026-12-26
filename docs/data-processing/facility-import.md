# Facility import

For the people who prepare facility files for the hub (hub staff and municipalities). The
processing behind it is [DP-004](DP-004-facility-imports.md); the screens are described in the
user guide, [Hub](../user-guide/hub.md).

**Facilities are organisations, not people.** Never enter the names of staff or responsible
persons, personal phone numbers or personal e-mails. Columns that look like personal data are
**dropped** on import and listed in the validation report; a mobile number in `public_phone` or
an e-mail of the form `first.last@…` in `public_email` is cleared and listed too. Give the
facility's public switchboard number and generic e-mail (for example `info@…`) instead.

## The template

Download it on the hub's **Facilities** screen: **XLSX** (with an `instructions` sheet in Greek
and English and one example row), **CSV** (header only) or **GeoPackage** (an empty point table
`facilities` in the hub CRS; the point gives the location, so `x`, `y`, `lon`, `lat` are not
needed). **One row per facility and service**: a facility with two services has two rows, with
the same facility columns.

| Column | Required | Meaning |
| --- | --- | --- |
| `facility_id` | no | Hub id of an existing facility (HF-…), to update it. Leave empty for a new facility. |
| `external_id` | no | Your own or an official registry code of the facility (optional); used to match rows to facilities on later imports. |
| `name` | yes | Name of the facility (an organisation, never a person). |
| `municipality` | yes | Municipality code, for example M-A. One municipality per file. |
| `x` | no | Easting in the hub CRS (metres), with y. Or give lon and lat. |
| `y` | no | Northing in the hub CRS (metres), with x. |
| `lon` | no | Longitude (WGS 84, degrees), with lat, if x and y are empty. |
| `lat` | no | Latitude (WGS 84, degrees), with lon. |
| `address` | no | Street address, stored as text only (it is not geocoded: coordinates are required). |
| `facility_type` | yes | Kind of facility, for example community_centre. |
| `service_id` | yes | One service the facility offers (from the services list). One row per facility and service: repeat the facility columns on each row. |
| `places` | no | Places for this service (a number, dot as decimal separator). |
| `staff` | no | Staff for this service, in persons (a number). |
| `throughput` | no | Services delivered per week: how many units of this service the facility actually delivered in a typical week, in the service's unit (a number). A check, not capacity. |
| `throughput_unit` | no | Unit of `throughput`; must be the service's unit (for example appointment, hour). Required when throughput is given. |
| `staff_hours_week` | no | Staff hours per week for this service: the hours of all its staff together in a typical week (a number). |
| `opening_hours` | no | Opening hours of this service, only when they differ from the facility's (`operating_hours`); same format. |
| `declared_max_week` | no | Declared maximum: the most units of this service the facility says it can deliver in a week, in the service's unit (a number). |
| `places_source` | no | Source level of `places` ([Capacity](#capacity-and-its-sources)). |
| `staff_source` | no | Source level of `staff` and `staff_hours_week`. |
| `hours_source` | no | Source level of the opening hours that apply to this service. |
| `declared_source` | no | Source level of `declared_max_week`. |
| `operating_hours` | no | Opening hours in the format below, for example `Mo-Fr 08:00-16:00; Sa 09:00-13:00`. |
| `status` | no | open (default) or closed. closed closes an existing facility. |
| `quality` | yes | Data quality: open_data, estimated or verified_by_municipality. |
| `public_phone` | no | Public switchboard number of the facility. Never a personal or mobile number. |
| `public_email` | no | Generic e-mail of the facility (for example info@…). Never a person's e-mail. |
| `source` | no | Where the data comes from (register, survey, open data portal). |
| `notes` | no | Free notes about the facility (no personal data). |

Numbers use a **dot** as decimal separator. A CSV must be UTF-8 with commas; a file saved by a
Greek-locale spreadsheet with semicolons is refused with a message (save it as `.xlsx`
instead). Limits: 5 MB and 5,000 rows per file (`SOLIDARITYNODE_HUB_MAX_FACILITY_FILE_MB`,
`SOLIDARITYNODE_HUB_MAX_FACILITY_ROWS`). No geocoding service is called: rows without
coordinates are errors, whatever their address.

### Capacity and its sources

The platform computes how much a facility can offer in a week from its places, staff hours and
opening hours: the smallest of them sets the limit (the bottleneck rule,
[Spec 01](../specs/01-accessibility-capacity.md), R15–R18; OQ-42). Fill in what you know.

- **`staff_hours_week`** is the total of all the staff of the service: 2 people of 35 hours each
  are 70. Do not subtract leave or sickness: the platform counts them separately, as availability.
- **`throughput` is what was delivered**, not what could be. It is never used as capacity: when it
  is higher than the capacity the rule gives, the platform warns that a value needs checking.
- **`declared_max_week` is what could be delivered**, as stated for the facility. It replaces the
  rule only when its source is at least as reliable as those of the rule.
- **Every value has its source level**, from the most to the least reliable:

| Level | The value comes from |
| --- | --- |
| `facility_data` | the facility's own data |
| `declared` | a statement of the municipality |
| `regulatory` | the operating licence, approved posts or programme specifications |
| `expert` | an expert's estimate |

For example, a desk with 2 members of staff, 70 staff hours a week, 120 appointments delivered in a
typical week and no declared maximum:

```text
service_id,places,staff,throughput,throughput_unit,staff_hours_week,places_source,staff_source,hours_source
S-SD,10,2,120,appointment,70,regulatory,facility_data,facility_data
```

Count staff only as numbers: never write names (see above).

### Opening hours

`operating_hours` holds the hours of the **facility**. When one service keeps other hours, write
them in its row under `opening_hours`, in the same format; hours equal to the facility's are the
same as an empty cell. `hours_source` covers whichever of the two applies to the service. A
package carries the facility's hours as those of the service only when `hours_source` is given.

The hours are read into a **weekly pattern** (for each weekday, the intervals when the facility
is open), which the package publishes as `operating_hours_pattern` next to the original text
(kept for display). The Paper 4 hourly model needs them structured (OQ-39).

```text
Mo-Fr 08:00-16:00; Sa 09:00-13:00
Mo,We 08:00-12:00,17:00-20:00; Fr 08:00-14:00
Mo-Su 00:00-24:00
Mo-Fr 08:00-16:00; Sa-Su off
```

- **Days** `Mo Tu We Th Fr Sa Su` (also `Mon … Sun`, and the Greek `Δε Τρ Τε Πε Πα Σα Κυ` or
  `Δευ Τρι Τετ Πεμ Παρ Σαβ Κυρ`; any case, with or without accents): single, separated by
  commas, or ascending ranges such as `Mo-Fr` or `Δε-Πα`. A day may appear in one rule only.
  Full day names (`Δευτέρα`) are not read.
- **Times** `HH:MM-HH:MM` from `00:00` to `24:00`, start before end; several intervals of one
  day separated by commas, not overlapping. `off` (or `κλειστά`) marks a closed day.
- **Rules** separated by `;` (the Greek question mark that Greek keyboards type is accepted).
- Days not named are **closed**.
- Not yet possible (OQ-39, open): public holidays, exceptions, seasonal hours, duty rotas
  (εφημερίες), intervals past midnight.

Readable hours are **stored, exported and published in the canonical form**: two-letter
English days, days with the same hours in one rule, rules in weekday order separated by `; `,
closed days left out. `Δευ-Παρ 08:00-16:00; Σαβ 09:00-13:00; Κυ κλειστά` and
`Mon-Fri 08:00-16:00; Sat 09:00-13:00` are both written `Mo-Fr 08:00-16:00; Sa 09:00-13:00`, so
the same hours in another accepted form are not a change.

A value in another form (for example "by appointment") is **kept as text and reported as a
warning** that quotes the piece that could not be read and an example; it does not block the
import, but the facility then has no weekly pattern. In a CSV file, a value with commas is
quoted (`"Mo,We 08:00-12:00"`), as spreadsheet programs do when saving.

## What the hub checks

| Finding | Severity |
| --- | --- |
| Required field empty, unknown service, number not readable (or with a comma), negative value | error |
| Source level that is not one of the four, or that has no value next to it | error |
| `opening_hours` of a service not in the format | error |
| Throughput unit not the unit of the service (for example `visit` for an appointment service) | error |
| Point outside the municipality, or in no spatial unit (the unit may belong to the neighbour, OQ-58) | error |
| `facility_id` that does not exist or belongs to another municipality | error |
| Rows of one facility that disagree | error |
| Column or value that looks like personal data (dropped) | warning |
| Column not in the template (ignored) | warning |
| Value without its source level (accepted; the capacity of the service cannot be computed without it) | warning |
| `operating_hours` not in the format (kept as text, no weekly pattern) | warning |
| Likely duplicate: same name in the municipality, or closer than 25 m (`SOLIDARITYNODE_HUB_DUPLICATE_DISTANCE_M`) | warning |
| Row matched to an existing facility by `external_id` | information |

A file with errors cannot be approved: fix it and upload it again. Warnings do not block.

## Matching and closing

1. A row with `facility_id` updates that facility.
2. Otherwise a row whose `external_id` belongs to a facility of the municipality updates it.
3. Otherwise the row is a **new** facility; the hub gives it a permanent id (`HF-000001`, …)
   when the changeset is approved. Ids are never reused.

Facilities **missing** from a file are **kept**. To close them, tick "this file is the complete
list of facilities of the municipality": the preview lists the closures and the approval asks
for their number. A facility is closed with an end date (`valid_to`), never deleted. To close
one facility, set its `status` to `closed` or use the edit form.

## Extending or correcting facilities

Download the current facilities of the municipality (**Facilities** screen, "Current
facilities in the template"), edit the file and import it again: rows keep their `facility_id`,
so only the changed fields appear in the preview. A file replaces the whole state of the
facilities it lists: a cell left empty, or a column left out, empties the value (the preview shows
it). The edit form keeps what you leave empty. Tick "corrections" when the changes only fix
errors; the next package then gets a patch version (for example 1.1.1) instead of a minor one.

A municipal installation can also send the edited file **from its own Submissions screen**: it
is checked there with the same checks on the active package, sent to the hub and checked again
([Working with the hub](../user-guide/hub-updates.md#submissions)).

Exports (templates, reports, facility lists) escape spreadsheet formulas: a text starting with
`=`, `+`, `-` or `@` is written with a leading apostrophe, so it is never run as a formula.
