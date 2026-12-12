# 0026. Map colours: one scale, better to worse

- Status: Accepted (2026-12-12)
- Date: 2026-12-12
- Deciders: maintainer
- Related: ADR 0007 (map library; its viridis and PuOr styling is replaced by this decision), ADR 0017 (uncertainty), `docs/i18n/phrasebook.md`; issue #252

## Context

Results maps used three palettes (viridis for values, PuOr for differences, blues for uncertainty). The colour of a value did not say whether it was good or bad, and the legend gave class limits but not what they meant. People reading a map could not tell which direction was better.

## Decision

1. **The colour says better or worse, not only the value.** Every indicator has its direction (`better`: lower, higher or none). One scale is used on every map: **blue is better, orange is worse**, with a light neutral in the middle. The comparison map uses the same colours, blue where A is better than B and orange where it is worse; the middle colour means no difference.
2. **An indicator without a direction** (counts, the diagnostic noise) is drawn in a **grey ramp**, so it never looks good or bad. The uncertainty map uses the same grey ramp, never the blue of "better". A difference of such an indicator is drawn in greys by its size (the sign is in the table).
3. **The legend explains.** A sentence above each value map says what the colour shows and which way is better; the two ends of the scale are named in words ("shorter time (better)" … "longer time (worse)"). Each indicator carries its sentence and its two end phrases in English and Greek, checked by `backend/tests/test_phrases.py`.
4. **The edge effect** is a purple outline, so it is not read as "worse".
5. **Words by indicator.** Times say "shorter / longer". "More accessible / less accessible" is used only for an indicator that measures accessibility (with OQ-46); the diagnostic model is not accessibility. No sentence interprets people (no "vulnerable", no "at risk"): it describes the quantity the map shows (AGENTS.md invariants 2 and 6).

The colours (Okabe-Ito based) were checked with the validator of the `dataviz` skill: each arm has monotone lightness, steps of at least 0.06 in lightness and a light end of at least 2:1 against the surface; the blue and the orange stay apart for protanopia and deuteranopia. The neutral middle has low contrast by design; the legend names it and the table gives the numbers.

| Use | Colours (light to dark) |
| --- | --- |
| Better (blue) | `#7DB0D8`, `#3D8CC4`, `#0072B2` |
| Neutral middle | `#F0F0F0` |
| Worse (orange) | `#E5A53A`, `#D46B00`, `#B03F00` |
| Grey ramp | `#ABABAB`, `#898989`, `#676767`, `#464646`, `#262626` |
| Edge effect outline | `#CC79A7` |

## Consequences

- One rule for every indicator, including those of Paper 1 (v0.3): a new indicator needs its direction and its two phrases before it can be mapped.
- Screenshots and the video show the new colours and are regenerated.
- Maps stay on a light basemap in the dark theme; the page around them follows the theme.
