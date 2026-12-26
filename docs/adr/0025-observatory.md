# 0025. Observatory: finding a service, in stages

- Status: Accepted for stage 1 (2026-12-11) and stage 2 (2026-12-13, OQ-57; amended 2026-12-26, #241: where the default is set); later stages proposed
- Date: 2026-12-11
- Deciders: maintainer
- Related: ADR 0012 (installation and hub), ADR 0014 (upward data flow), ADR 0010 (request privacy), ADR 0020 (Paper 4 and the digital twin), OQ-46, OQ-57; issues #238, #239, #240, #241

## Context

Residents ask where they can get a service and how long it takes. Analysts need to see what an area's residents would be advised. The platform already computes travel times by mode from each area to each facility, and from v0.3 the coverage of each facility (OQ-46).

Constraints: results of a municipal installation do not leave it until ADR 0014 part B and ADR 0010 are decided; requests from citizens (tickets) are not collected; live facility state belongs to Paper 4; a digital twin is not assumed (invariant 8).

## Options

1. **A public site now**, fed by the hub: needs results to leave the installations, which is not decided.
2. **A map option inside the analysis**, for signed-in users of an installation: uses only the installation's own data; no data leaves it.
3. **Wait** until live data exist.

## Decision

**Option 2 first, as a map option "Find a service"; a public observatory at the hub later.** In stages:

1. **v0.2, #239.** A signed-in user picks a service, a spatial unit and a mode; the map shows the open facilities with their travel times and suggests the nearest open one. No address is sent or stored. The rule that suggests a facility takes the **burden of each facility** as an input, the same for all facilities at this stage.
2. **v0.3, #241, after OQ-57.** The burden is the facility's **coverage category** of the baseline run (a typical week). The user sets how many minutes more they accept to go for a less burdened facility, with a default from the municipality; 0 until a default exists. The page says "less burdened" (EL «λιγότερο επιβαρυμένη»). Amended 2026-12-26 (maintainer, #241):
   - The municipality's default is set on the **Parameters** page, in its own part "Service search", by analysts and administrators. It is **not** a parameter of the model: it is stored apart from the parameter set (ADR 0021), in the table `service_search_defaults` with who changed it and when, and changes neither the set's version or hash nor any run.
   - The category is read from the newest succeeded Paper 1 run of the current situation on the active data, not from a run with the plain cut-off. Without one, the nearest facility is suggested and the page says why.
   - A facility without a category (no demand reaches it) counts as the worst category, so it is never preferred for its burden.
3. **Later, with Paper 4 and ADR 0014 part B.** A public observatory at the hub, without sign-in, that shows facilities and travel times and suggests a facility; the burden then comes from the live state of each facility. Only what a municipality approves is published. What a download of baseline results contains, a subscription and the data licence are decided then.

Only the **baseline state** is shown, never a what-if scenario (scenarios stay private or shared by their owner).

## Consequences

- Nothing leaves an installation in stages 1 and 2, so ADR 0014 part B is not needed yet.
- Changing the burden from coverage to live state changes one input, not the rule. No live-state machinery is built before Paper 4.
- Open for the later stage: what a subscription is (updates by e-mail would be personal data), the licence for data downloads, who may publish (the municipality only, or also the hub).
- Limits to state on the page: coverage is a typical week, not today's queue; if everyone is sent to the same facility, its coverage no longer holds.
- Revisit when ADR 0014 part B or ADR 0010 is decided.
