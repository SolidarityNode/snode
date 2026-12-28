"""Backend messages for people: English templates with stable codes (see core ``messages``).

Every error and status text the API returns to the UI is rendered from here. ``make schemas``
exports these with core's templates to ``docs/schemas/messages.json``; the frontend translates
by code. Package validation errors (``services/packages.py``) are the exception: technical
diagnostics for administrators that quote file, table and column names, shown in English under
a translated heading (docs/i18n/glossary.md).
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from solidaritynode_core.model.messages import CORE_MESSAGES, render

__all__ = ["BACKEND_MESSAGES", "HUB_MESSAGES", "all_messages", "messages_json", "msg"]

HUB_MESSAGES: Final[Mapping[str, str]] = MappingProxyType(
    {
        # Hub: general errors
        "hub.error.municipality_unknown": (
            "municipality {municipality} is not in the registered boundaries"
        ),
        "hub.error.transition_not_allowed": (
            "{municipality}: the status cannot change from {current} to {target}"
        ),
        "hub.error.source_not_found": "source {id} not found",
        "hub.error.changeset_not_found": "changeset {id} not found",
        "hub.error.changeset_decided": "changeset {id} was already {state}",
        "hub.error.facility_not_found": "facility {id} not found",
        "hub.error.study_area_not_found": "study area {id} not found",
        "hub.error.study_area_exists": "study area {id} already exists",
        "hub.error.package_not_found": "package {id} {version} not found",
        "hub.error.job_not_found": "job not found",
        "hub.error.not_onboarded": (
            "municipality {municipality} has no base data yet: run the base step first"
        ),
        # Hub: raw sources
        "hub.source.field_required": "{field} is required",
        "hub.source.unknown_layer_type": "unknown layer type {layer_type} (allowed: {allowed})",
        "hub.source.bad_note": "processing note {note} must look like DP-001",
        "hub.source.bad_quality": "unknown quality {quality}",
        "hub.source.not_gpkg": "{file} is not a GeoPackage: {detail}",
        "hub.source.missing_table": "{file} has no {kinds} table with the columns {columns}",
        "hub.source.settlements_and_blocks": (
            "{file}: settlements and building blocks need two tables; the only table with "
            "settlements also has block_code"
        ),
        "hub.source.no_total_population": (
            "the spatial units have no column total_population: data packages will not give the "
            "number of all residents, which the accessibility model needs"
        ),
        "hub.source.not_utf8": "{file} is not UTF-8 text",
        "hub.source.missing_columns": "{file}: the header row lacks {columns}",
        "hub.source.too_large": "the file is larger than {limit} MB",
        "hub.transit.not_zip": "{file}: a public transport feed must be a GTFS .zip file",
        "hub.transit.missing_file": "{file}: the GTFS feed lacks {name}",
        "hub.transit.no_weekly_calendar": (
            "{file}: calendar.txt has no rows; a feed with dates only (calendar_dates.txt) gives "
            "no typical week"
        ),
        "hub.transit.summary": (
            "public transport: {stops} stops, {routes} lines and {trips} trips in the package"
        ),
        "hub.transit.outside": "{count} stop(s) outside the study area left out: {stops}",
        "hub.transit.far": (
            "{count} stop(s) farther than {limit} m from the walking network left out (the road "
            "may be missing from the network data): {stops}"
        ),
        "hub.transit.dates_only": (
            "{count} trip(s) run only on given dates (calendar_dates.txt), not in a typical "
            "week, and were left out"
        ),
        "hub.source.empty": "the file is empty",
        "hub.source.version_conflict": (
            "source {name} version {version} is already registered with different content; "
            "register it as a new version"
        ),
        # Hub: base step of onboarding (DP-003)
        "hub.base.missing_sources": "register these source types first: {layers}",
        "hub.base.already_running": "a base step for {municipality} is already queued or running",
        "hub.base.crs_unknown": "source {source} declares the CRS {crs}, which is not an EPSG code",
        "hub.base.reprojected": "source {source} was reprojected from {source_crs} to {crs}",
        "hub.base.municipality_without_code": ("a boundary without municipality_code was skipped"),
        "hub.base.invalid_geometry": "{layer} {id}: invalid geometry",
        "hub.base.duplicate_code": "{layer}: the code {id} appears {count} times",
        "hub.base.no_units": "municipality {municipality} has no spatial units in the source",
        "hub.base.node_without_code": "a network node without node_code was found",
        "hub.base.edges_outside": "{count} edge(s) with an end outside the area were left out",
        "hub.base.edge_values": (
            "edge {id}: length missing or negative, a travel time negative, or no mode with a "
            "travel time"
        ),
        "hub.base.elevation_value": "network node {id}: elevation_m is not a number of metres",
        "hub.base.no_elevation": (
            "{count} network node(s) have no elevation: the slope of their edges is left empty "
            "and they count as flat on foot"
        ),
        "hub.base.slope_twice": (
            "{count} walking edge(s) have a slope and different walking times per direction "
            "({edges}). The platform adds the slope to walking times, so give them for flat "
            "ground, or the slope may count twice"
        ),
        "hub.base.steps": (
            "{count} edge(s) are flights of steps; OpenStreetMap often lacks steps, so check "
            "where they matter"
        ),
        "hub.base.centroid_rule": (
            "{count} spatial unit(s) were linked to the network node nearest to a point inside "
            "them (DP-003)"
        ),
        "hub.base.unit_without_node": "spatial unit {id} has no network node",
        "hub.base.components": (
            "{mode}: the network of the area has {count} strongly connected part(s)"
        ),
        "hub.base.unit_disconnected": (
            "spatial unit {id}, {mode}: its node {node} is not connected to the main network"
        ),
        "hub.base.unit_no_return": (
            "spatial unit {id}, {mode}: from its node {node} the main network can be reached, "
            "but the way back is missing (check one-way edges)"
        ),
        "hub.base.unit_no_exit": (
            "spatial unit {id}, {mode}: its node {node} can be reached from the main network, "
            "but there is no way out (check one-way edges)"
        ),
        "hub.base.no_direction": (
            "the network source has no direction information: every edge has the same time "
            "both ways"
        ),
        "hub.base.one_way": "{mode}: {count} one-way edge(s)",
        "hub.base.direction_unknown": (
            "edge {id}: direction value {value} in {column} is not recognised; taken as both "
            "directions"
        ),
        "hub.base.population_unknown_group": "population line {line}: unknown group {group}",
        "hub.base.population_not_count": ("population line {line}: {value} is not a whole number"),
        "hub.base.population_duplicate": "population: spatial unit {unit} has group {group} twice",
        "hub.base.population_missing": "population: spatial unit {unit} has no value for {groups}",
        "hub.base.population_total": "population of {municipality}: {total} (all groups summed)",
        "hub.base.total_population_value": (
            "spatial unit {id}: total_population {value} is not a whole number of residents"
        ),
        "hub.base.total_population_small": (
            "spatial unit {id}: total_population {total} is smaller than the population of {groups}"
        ),
        "hub.base.total_population_missing": (
            "spatial units without the number of all residents (total_population): "
            "{count} ({units})"
        ),
        "hub.base.total_population_by_area": (
            "spatial unit {id}: all its residents were shared among its parts by residential "
            "area, an estimate: {parts}"
        ),
        "hub.base.total_population_part_small": (
            "spatial unit {id}: its share of all residents by residential area, {total}, is "
            "smaller than the population of {groups}, so it was left out"
        ),
        "hub.base.population_mismatch": (
            "population of {municipality}: {stored} stored but {source} in the source"
        ),
        "hub.base.no_settlements": (
            "no settlements source is registered: a spatial unit across a municipal boundary "
            "stays whole, in the municipality of its source (OQ-58)"
        ),
        "hub.base.settlement_without_code": "{layer}: a settlement or building block has no code",
        "hub.base.origin_incomplete": (
            "origins of spatial unit {unit}: a row has no origin_id or no point"
        ),
        "hub.base.origin_share_value": (
            "origin {id} of spatial unit {unit}: population_share {value} is not a number above 0 "
            "and up to 1"
        ),
        "hub.base.origin_shares": (
            "origins of spatial unit {unit}: their population shares sum to {total}, not to 1"
        ),
        "hub.base.origin_node_unknown": (
            "origin {id} of spatial unit {unit}: node {node} is not in the network source"
        ),
        "hub.base.origin_node_outside": (
            "{count} origin(s) on a network node outside the area of this base step: {origins}; "
            "run the base step of the municipality of that node before a package holds them"
        ),
        "hub.base.origin_unit_split": (
            "spatial unit {id} was split at a municipal boundary, so the origins given for the "
            "whole unit were not used; give the origins of each part: {parts}"
        ),
        "hub.base.origins_missing": (
            "{count} spatial unit(s) have no origin in the origins source, while others have: "
            "{units}; a data package needs origins for all its spatial units or for none"
        ),
        "hub.base.no_origins": (
            "the origins source has no origin for the spatial units of this area: travel times "
            "start from one node per spatial unit"
        ),
        "hub.base.unit_split": (
            "spatial unit {id} has residents in more than one municipality and was split at the "
            "boundary: {parts}"
        ),
        "hub.base.residents_by_settlement": (
            "spatial unit {id}: every settlement lies in one municipality, so each part has the "
            "residents of its own settlements"
        ),
        "hub.base.residents_by_block": (
            "spatial unit {id}: the boundary cuts settlement {settlement}; each part has the "
            "residents of the building blocks on its side"
        ),
        "hub.base.residents_by_area": (
            "spatial unit {id}: the boundary cuts settlement {settlement}; its residents were "
            "shared by residential area ({shares}), an estimate"
        ),
        "hub.base.residents_unit_by_area": (
            "spatial unit {id}: its population is not given per settlement, so it was shared by "
            "residential area ({shares}), an estimate"
        ),
        "hub.base.boundary_uninhabited": (
            "{count} spatial unit(s) have residents on one side only of a municipal boundary that"
            " crosses them and stay whole: {units}"
        ),
        "hub.base.boundary_no_settlements": (
            "{count} spatial unit(s) are crossed by a municipal boundary and have no settlement "
            "in the source; they stay whole, in the municipality of their source: {units}"
        ),
        "hub.base.unit_municipality": (
            "spatial unit {id} belongs to {municipality}, where its settlements are; its source "
            "says {source}"
        ),
        "hub.base.facilities_relinked": (
            "{count} facility(ies) moved to the spatial unit that now contains them"
        ),
        "hub.base.facility_far_node": (
            "facility {id} ({municipality}) is linked to network node {node}, {distance_m} m away, "
            "but its nearest open node is {nearest}, {nearest_m} m away; import the facility again "
            "to link it to that node"
        ),
        "hub.base.corrections_kept": (
            "{count} edge(s) corrected in the hub keep their correction (DP-003)"
        ),
        "hub.base.correction_dropped": (
            "edge {id}: the source now draws it between other nodes or the other way round, so "
            "its correction in the hub was not kept; check the edge and correct it again if needed"
        ),
        "hub.base.correction_source_changed": (
            "edge {id}: the source has new values where the hub has a correction; the correction "
            "was kept, so check the edge, then correct it again or propose the same values to "
            "confirm the correction"
        ),
        "hub.base.correction_no_mode": (
            "edge {id}: with its correction in the hub and the source's new values no mode could "
            "use it, so the correction was not kept; check the edge and correct it again if needed"
        ),
        "hub.base.correction_closed": (
            "edge {id}, corrected in the hub, is no longer in the source, so it was closed and its "
            "correction is not used; if the source now draws it as another edge, correct that edge"
        ),
        "hub.base.population_unknown_place": (
            "population of spatial unit {unit}: not found inside it in the settlements source: "
            "{places}"
        ),
        "hub.base.population_block_alone": (
            "population line {line}: building block {block} without a settlement_code"
        ),
        "hub.base.population_two_levels": (
            "population of spatial unit {unit}: group {group} is given for {place} and also for "
            "the whole that contains it"
        ),
        "hub.base.source_unreadable": "a source could not be read: {detail}",
        "hub.base.cancelled": "cancelled; nothing was stored",
        "hub.base.crashed": "the base step failed and nothing was stored: {detail}",
        "hub.base.stopped": "stopped by {errors} error(s); nothing was stored",
        "hub.base.summary": (
            "{municipality}: {added} feature(s) added, {changed} changed, {closed} closed"
        ),
        "hub.base.status_note": "base step, processing record {record}",
        # Hub: facility import and changesets (DP-004)
        "hub.import.unsupported_type": "{file}: unsupported file type (use .csv, .xlsx or .gpkg)",
        "hub.import.not_utf8": "{file} is not UTF-8 text; save it as CSV UTF-8 or as .xlsx",
        "hub.import.semicolon": (
            "{file} uses ';' as delimiter (as a Greek-locale spreadsheet does); save it as .xlsx, "
            "or as CSV with commas and a dot as decimal separator"
        ),
        "hub.import.unreadable": "{file} cannot be read: {detail}",
        "hub.import.too_many_rows": "the file has more than {limit} rows; split it",
        "hub.import.no_rows": "{file} has no data rows",
        "hub.import.no_header": "the file has no header row",
        "hub.import.personal_column": (
            "column {column} looks like personal data and was dropped (facilities are "
            "organisations, not people)"
        ),
        "hub.import.unknown_column": "column {column} is not in the template and was ignored",
        "hub.import.personal_value": (
            "row {row}, {column}: looks like personal contact data and was dropped; give the "
            "facility's public switchboard or generic e-mail"
        ),
        "hub.import.hours_unreadable": (
            "row {row}: opening hours {value} could not be read at {part}; they are kept as "
            "text but not used. Write them for example as {example} (days Mo Tu We Th Fr Sa "
            "Su or Δε Τρ Τε Πε Πα Σα Κυ, times HH:MM-HH:MM, rules separated by ;)"
        ),
        "hub.import.hours_missing": (
            "row {row}: no opening hours; Find a service cannot tell when this facility is "
            "open. Write them for example as {example}"
        ),
        "hub.import.service_hours_unreadable": (
            "row {row}, opening_hours: {value} could not be read at {part}. Write the service's "
            "hours for example as {example}, or leave the cell empty when they are the facility's"
        ),
        "hub.import.bad_source_level": (
            "row {row}, {column}: {value} is not a source level (facility_data, declared, "
            "regulatory or expert)"
        ),
        "hub.import.source_without_value": (
            "row {row}: {column} is given, but {value} is empty; fill in the value or clear the "
            "source level"
        ),
        "hub.import.source_missing": (
            "row {row}: values without their source level; fill in {columns}, otherwise the "
            "capacity of this service cannot be computed"
        ),
        "hub.import.required": "row {row}: {column} is required",
        "hub.import.other_municipality": (
            "row {row}: municipality {value} is not the municipality of this import "
            "({municipality})"
        ),
        "hub.import.unknown_service": "row {row}: unknown service {service}",
        "hub.import.wrong_unit": (
            "row {row}: throughput unit {unit} does not match the unit of {service} ({expected})"
        ),
        "hub.import.comma_decimal": (
            "row {row}, {column}: {value} uses a comma as decimal separator; use a dot"
        ),
        "hub.import.not_number": "row {row}, {column}: {value} is not a number",
        "hub.import.negative": "row {row}, {column}: {value} must not be negative",
        "hub.import.bad_quality": (
            "row {row}: unknown quality {value} (open_data, estimated or verified_by_municipality)"
        ),
        "hub.import.bad_status": "row {row}: status must be open or closed, not {value}",
        "hub.import.inconsistent": (
            "row {row}: {column} differs from an earlier row of the same facility"
        ),
        "hub.import.duplicate_service": (
            "row {row}: service {service} appears twice for one facility"
        ),
        "hub.import.no_coordinates": (
            "row {row}: no coordinates; give x and y or lon and lat (addresses are not geocoded)"
        ),
        "hub.import.outside_municipality": (
            "row {row}: the point is outside municipality {municipality}"
        ),
        "hub.import.no_unit": "row {row}: no spatial unit of {municipality} contains the point",
        "hub.import.unknown_id": (
            "row {row}: facility {id} does not exist; leave facility_id empty for a new facility"
        ),
        "hub.import.id_other_municipality": (
            "row {row}: facility {id} belongs to another municipality, not {municipality}"
        ),
        "hub.import.matched_external": (
            "row {row}: matched facility {id} by external id {external_id}"
        ),
        "hub.import.matched_twice": "row {row}: facility {id} appears twice in the file",
        "hub.import.new_closed": "row {row}: a new facility cannot be closed",
        "hub.import.duplicate_name": (
            "row {row}: same name as {other} in this municipality (likely duplicate)"
        ),
        "hub.import.duplicate_near": "row {row}: {distance} m from {other} (likely duplicate)",
        "hub.import.complete_list": (
            "complete list of {municipality}: {count} open facility(ies) not in the file will be "
            "closed"
        ),
        "hub.import.has_errors": (
            "changeset {id} has errors in its validation report; fix the file and upload it again"
        ),
        "hub.import.confirm_close": (
            "confirm the complete list of {municipality}: type the number of facilities that will "
            "be closed ({count})"
        ),
        "hub.import.stale": (
            "facility {id} changed after this preview was made; upload the file again"
        ),
        "hub.import.summary": (
            "changeset {changeset} ({municipality}): {added} added, {updated} updated, "
            "{closed} closed"
        ),
        "hub.import.status_note": "first approved facility changeset {changeset}",
        # Hub: corrections of network edges (DP-003 step 5c; #188)
        "hub.edge.not_found": "edge {id} not found",
        "hub.edge.closed": "edge {id} is closed and cannot be corrected",
        "hub.edge.no_changes": "nothing changes on edge {id}",
        "hub.edge.confirms": (
            "edge {id}: no value changes; approving confirms the correction after the source "
            "changed"
        ),
        "hub.edge.minutes_from_to": (
            "edge {id}, {mode}: give the minutes as drawn (from → to), a number above 0"
        ),
        "hub.edge.minutes_to_from": (
            "edge {id}, {mode}: give the minutes against the drawing (to → from), a number above 0"
        ),
        "hub.edge.minutes_closed": (
            "edge {id}, {mode}: minutes were given for a direction that is not open"
        ),
        "hub.edge.no_mode": "edge {id}: at least one mode must be able to use it",
        "hub.edge.has_errors": "changeset {id} has errors; correct the edge again",
        "hub.edge.stale": "edge {id} changed after this preview was made; correct it again",
        "hub.edge.base_running": (
            "a base step is updating the network now; approve the correction when it ends"
        ),
        "hub.edge.summary": "changeset {changeset} ({municipality}): edge {id} corrected",
        "hub.edge.confirm_summary": (
            "changeset {changeset} ({municipality}): correction of edge {id} confirmed"
        ),
        "hub.edge.check_summary": (
            "connectivity check of {municipality} after a correction: {count} warning(s)"
        ),
        "hub.edge.check_cancelled": "the connectivity check was cancelled",
        "hub.edge.check_failed": "the connectivity check failed: {detail}",
        # Hub: study areas, publishing and propagation (DP-006)
        "hub.study_area.bad_id": (
            "study area id {id} must be 2-63 lower-case letters, digits or hyphens"
        ),
        "hub.study_area.bad_rule": "unknown buffer rule {rule}",
        "hub.publish.building": "version {version} of {id} is being built; wait for it to finish",
        "hub.publish.no_changes": (
            "nothing changed for {id} since version {version}; there is nothing to publish"
        ),
        "hub.publish.no_total_population": (
            "spatial units without the number of all residents: {count} ({units}). The "
            "accessibility model cannot run on this package"
        ),
        "hub.publish.origins_missing": (
            "{count} spatial unit(s) of the package have no origin, while others have: {units}. "
            "Register a version of the origins source with all of them and run the base step again"
        ),
        "hub.publish.origin_shares": (
            "the population shares of the origins do not sum to 1 for spatial units {units}. Run "
            "the base step again for their municipalities"
        ),
        "hub.publish.origin_nodes": (
            "origins on a network node that the hub does not have or has closed: {origins}. Run "
            "the base step of the municipality of that node, or correct the origins source"
        ),
        "hub.publish.failed": "publishing failed; nothing was published: {detail}",
        "hub.publish.invalid": "the assembled package does not pass the import checks: {detail}",
        "hub.publish.summary": "published {id} {version}",
        "hub.publish.status_note": "published in {id} {version}",
        "hub.publish.initial": "First version of study area {id}.",
        # Hub: parameter set of a study area (ADR 0021; #121)
        "hub.parameters.invalid": "the parameter set is refused: {detail}",
        "hub.parameters.no_catalogue": (
            "register the groups and services sources first: the parameter set is checked "
            "against them"
        ),
        "hub.parameters.unchanged": (
            "the parameter set is the same as version {version}; nothing was saved"
        ),
        "hub.parameters.changelog": "parameter set version {version}",
        "hub.buffer.changelog": "buffer time limit {before:g} -> {after:g} min",
        # Coverage version of a layer last changed by a changeset (hub matrix, package coverage)
        "hub.coverage.changeset": "changeset {id}",
        # Submissions from municipal installations (ADR 0014 Part A)
        "hub.submission.not_core": (
            "municipality {municipality} is not a core municipality of this installation's "
            "study area; only core municipalities can be corrected from here"
        ),
        "hub.submission.source": (
            "submitted by municipality {municipality} (installation {installation}, user {user}, "
            "{role})"
        ),
        "hub.submission.attribution": "Municipality {municipality}",
        "hub.submission.other_installation": (
            "submission {id} was already received from another installation"
        ),
        "hub.submission.validation_failed": (
            "rejected by the hub's validation; see the validation report"
        ),
        "hub.submission.withdrawn_note": "withdrawn by the municipality",
        "hub.submission.not_found": "submission {id} not found",
        "hub.submission.review_not_started": (
            "submission {id} is decided only after Start review (until then the municipality "
            "may withdraw it)"
        ),
        "hub.submission.review_started": (
            "submission {id} can no longer be withdrawn: the hub has started reviewing it"
        ),
        "hub.submission.unresolved_conflicts": (
            "changeset {id} has conflicts: choose for each one whether to apply the "
            "municipality's change or keep the hub's value"
        ),
        "hub.submission.bad_file": "this is not a valid submission file: {detail}",
        "hub.submission.bad_signature": (
            "the submission file's signature does not match a registered installation"
        ),
        "hub.submission.study_area_missing": (
            "study area {id} of this installation is not registered in the hub yet"
        ),
        # Submissions of parameter overrides (ADR 0014 A10; #122)
        "hub.parameter_submission.not_found": "parameter submission {id} not found",
        "hub.parameter_submission.decided": "parameter submission {id} was already {state}",
        "hub.parameter_submission.other_area": (
            "this installation serves study area {expected}; it cannot submit parameters of {id}"
        ),
        "hub.parameter_submission.bad": "the submitted rows cannot be read: {detail}",
        "hub.parameter_submission.no_set": (
            "study area {id} has no parameter set in the hub yet, so no value can be adopted"
        ),
        "hub.parameter_submission.unresolved_conflicts": (
            "parameter submission {id} has conflicts: choose for each one whether to apply the "
            "municipality's change or keep the hub's value"
        ),
        "hub.parameter_submission.nothing_adopted": (
            "every value of parameter submission {id} keeps the hub's; reject it instead"
        ),
        "hub.parameter_submission.adopted": (
            "values adopted from {installation} (parameter submission {id})"
        ),
        "hub.parameter_submission.attribution": "Municipal installation {installation}",
        "hub.installation.not_found": "installation {id} not found",
        "hub.installation.exists": "an installation named {name} already exists",
        "hub.installation.unauthorised": "missing, unknown or revoked installation token",
        "hub.installation.bad_token": (
            "an installation token has the form sn_inst_<installation id>_<secret>"
        ),
        # Submissions from this municipal installation to the hub (ADR 0014 Part A)
        "submission.not_found": "submission {id} not found",
        "submission.not_draft": "submission {id} has already been sent",
        "submission.has_errors": (
            "submission {id} has errors in its validation report; fix the file and check it again"
        ),
        "submission.nothing_to_send": (
            "submission {id} would change nothing in the hub; there is nothing to send"
        ),
        "submission.no_hub": (
            "no hub connection is configured; export a submission file and give it to the hub"
        ),
        "submission.no_token": (
            "an installation token of the form sn_inst_<installation id>_<secret> is needed to "
            "sign a submission file"
        ),
        "submission.sync_off": (
            "contact with the hub is switched off on this installation; export a submission "
            "file and give it to the hub"
        ),
        "submission.download_failed": "the download failed: {detail}",
        "submission.only_submitter": "only who made the submission, or an administrator",
        "submission.not_withdrawable": "submission {id} can no longer be withdrawn",
        "submission.withdraw_requested": (
            "withdrawal requested; it reaches the hub with the next check"
        ),
        "submission.withdraw_refused": (
            "the hub refused the withdrawal: it has started reviewing the submission"
        ),
        "submission.now_local_only": (
            "withdrawal: one of its values is now marked as computed from operation data, "
            "which stays in this installation"
        ),
        "submission.needs_local_value": (
            "not all changes were included: the configuration of {services} needs a value "
            "computed from operation data, which stays in this installation"
        ),
        "submission.operation_data": (
            "submission {id} has a value computed from operation data; it does not leave this "
            "installation"
        ),
        "submission.hub_unreachable": "the hub could not be reached: {detail}",
        "submission.hub_refused": "the hub answered with status {status}",
        "submission.no_such_version": "the hub has not published version {version}",
        "submission.checksum_mismatch": (
            "the downloaded package {version} does not match the SHA-256 the hub published; "
            "it was not kept"
        ),
    }
)
"""Hub message templates by code (ADR 0012); part of :data:`BACKEND_MESSAGES`."""

BACKEND_MESSAGES: Final[Mapping[str, str]] = MappingProxyType(
    {
        **HUB_MESSAGES,
        # Sign-in and roles (ADR 0015, ADR 0023)
        "error.login_required": "login required",
        "error.requires_role": "requires role {roles}",
        "error.requires_editor": "requires role analyst or admin",
        "auth.sign_in_sent": (
            "if the address is registered, we sent a link and a code to it; they expire in "
            "{minutes} minutes"
        ),
        "error.wrong_code": "wrong or expired code",
        "error.link_invalid": (
            "this sign-in link has expired or was already used; ask for a new one"
        ),
        "error.too_many_attempts": "too many failed sign-in attempts; try again later",
        "error.too_many_requests": (
            "too many requests for sign-in e-mails from this network address; try again later"
        ),
        "error.bad_email": "not a valid e-mail address",
        "error.bad_name": "give a name of 1 to 100 characters",
        "error.unknown_language": "unknown language {language}",
        "error.user_exists": "a user with the e-mail address {email} already exists",
        "error.unknown_role": "unknown role {role}",
        "error.user_not_found": "user not found",
        "error.self_demote": "you cannot demote or block yourself",
        "error.last_admin": "the last active administrator cannot be blocked or demoted",
        "error.email_required": "give the user an e-mail address before unblocking them",
        # Health
        "error.database_unavailable": "database unavailable",
        # Data
        "error.package_or_staging": "give a package name or a staging id",
        "error.no_data": "no data package imported yet",
        "error.data_version_not_found": "data version not found",
        "error.unknown_layer": "unknown layer {layer}",
        "error.empty_upload": "empty upload",
        "error.upload_too_large": "package larger than 64 MB",
        "error.other_study_area": (
            "this package ({package}) is for a different study area than the active data "
            "({active}); type the package id {package} to confirm the import"
        ),
        # Scenarios
        "find.no_data": "No data version is active, so no service can be searched.",
        "find.unknown_service": "Service {service} is not in the active data version.",
        "find.unknown_unit": "Spatial unit {unit} is not in the active data version.",
        "find.bad_time": "Give both the weekday and the time (HH:MM), or neither.",
        "route.unknown_service": "Service {service} is not in the data version of this run.",
        "error.scenario_not_found": "scenario not found",
        "error.version_not_found": "version not found",
        "error.scenario_version_not_found": "scenario version not found",
        "error.scenario_mismatch": "the scenario does not match the data",
        "error.scenario_mismatch_in": "the scenario does not match data {version}",
        "error.only_owner_edit": "only the owner or an admin can edit",
        "error.only_owner_delete": "only the owner or an admin can delete",
        "error.only_owner_run": "only the owner or an admin can run it",
        "error.hard_delete_has_runs": (
            "the scenario has {runs} run(s); it can only be deleted softly"
        ),
        # Scenarios the platform names (stored in scenario versions; translated by template)
        "scenario.copy_name": "Copy of {name}",
        "scenario.new_facility_needs_places": (
            "new facility {facility}, {service}: give the places, which the service uses"
        ),
        "scenario.new_facility_needs_staff_hours_week": (
            "new facility {facility}, {service}: give the staff hours per week, which the service "
            "uses"
        ),
        "scenario.new_facility_needs_opening_hours_week": (
            "new facility {facility}, {service}: give the hours open per week, which the service "
            "uses"
        ),
        "scenario.baseline_description": "Empty overlay on data {package} {version}.",
        # Runs
        "compare.cross_versions": "Same scenario across data versions {b} → {a}",
        "compare.same_version": "Same data version {version}",
        "error.run_not_found": "run not found",
        "error.preview_not_found": (
            "preview not found: it was replaced or deleted; start a new preview"
        ),
        "error.preview_not_ready": "the preview has no results yet, or it did not finish",
        "error.only_starter_cancel": "only who started the run or an admin",
        "error.no_results": "the run has no results (not succeeded)",
        "error.no_totals": (
            "this run was made before municipality totals were stored; start it again to get them"
        ),
        "error.no_baseline": "no succeeded baseline run on data {version} yet",
        "error.no_baseline_model": (
            "no succeeded baseline run of model {model} on data {version} yet"
        ),
        "error.compare_models": (
            "the runs use different models ({a} and {b}); compare runs of the same model"
        ),
        "error.no_baseline_cutoff": (
            "no finished run of the current situation with the plain cut-off on data {version} "
            "yet; start one from the page of a run of the current situation"
        ),
        "error.compare_weight_forms": (
            "the runs use different forms of the access weight (gradual decrease and "
            "plain cut-off); compare them only for the same scenario with the same content, "
            "on the same data version"
        ),
        "error.compare_data_versions": (
            "the runs use different data versions ({a} and {b}); compare runs on the same "
            "data version, or two runs of the same scenario"
        ),
        "error.samples_missing": "samples file of run {run} is missing: {file}",
        "error.samples_mismatch": (
            "samples file of run {run} does not match its recorded SHA-256: it was "
            "damaged or changed after the run"
        ),
        "error.samples_other_run": "samples file {file} belongs to run {other}, not {run}",
        "error.samples_deleted": (
            "the samples of this run were deleted after the retention period; recompute them "
            "(they are then available for {days} days)"
        ),
        "error.samples_none": "this run has no samples",
        "error.samples_recompute_mismatch": (
            "the recomputed samples of run {run} differ from the recorded ones (the platform "
            "changed since the run); nothing was replaced; start a new run of the scenario"
        ),
        "run.reuse_refused": (
            "An earlier run with the same inputs was not reused because its results file "
            "failed the integrity check ({details}). This run computes the results again."
        ),
        "run.reuse_refused_item": "run {run}: {detail}",
        "run.cancelled_running": "Cancelled by a user while running.",
        "run.cancelled_queued": "Cancelled before it started.",
        "run.interrupted": (
            "Interrupted: the worker ({worker}) stopped while this run was running ({when}). "
            "No results were stored. Start the run again."
        ),
        "run.failed_exception": "{type}: {detail}",
        "run.no_heartbeat": "no heartbeat since {time}",
        "run.never_started": "never started",
        "run.timed_out": (
            "Stopped: the job ran longer than the maximum runtime of {limit:g} s set for "
            "'{kind}' jobs (SOLIDARITYNODE_JOB_MAX_RUNTIME_SECONDS). No results were stored."
        ),
        "run.queued_other_code": (
            "This run was queued for code {queued}, but the platform now runs code {current} "
            "(it was upgraded or rebuilt before the run started). The run cannot be reproduced "
            "as recorded. Start the run again."
        ),
        "preview.interrupted": (
            "The preview stopped, because the worker ({worker}) stopped ({when}). Start it again."
        ),
        "preview.other_code": (
            "The platform was updated while the preview was waiting. Start it again."
        ),
        "params.invalid": "the override set has problems; nothing was saved",
        "params.not_a_number": (
            "{where}: '{value}' is not a number (write digits only, with a point for decimals)"
        ),
        # Service configuration (ADR 0021): ``where`` names the row that breaks the rule
        "params.visit_length": (
            "{where}: visit_length_min must be a number of minutes > 0 and at most 1440"
        ),
        "params.no_staff_t0": (
            "{where}: staff travel needs a t0_staff row for {service} and mode {modes} "
            "(the staff use the fastest mode)"
        ),
        "params.unused_staff_t0": (
            "{where}: t0_staff rows only for staff-travel services, but {service} has one"
        ),
        "params.no_productivity": (
            "{where}: {service} uses {component}, but no productivity row has it"
        ),
        "params.no_component": "{where}: {service} needs at least one capacity component",
        "run.no_parameter_set": (
            "data version {version} has no parameter set (parameters/ layer); the accessibility "
            "model needs one"
        ),
        "run.no_weight_form": (
            "model {model} has no access weight, so the plain cut-off does not apply; it needs "
            "data with a parameter set"
        ),
        "run.queued_other_model": (
            "This run was queued for model {model} {queued}, but the platform now has "
            "{current}. Start the run again."
        ),
    }
)
"""Backend message templates by code."""


def msg(code: str, /, **params: object) -> str:
    """Return backend message ``code`` rendered with ``params``."""
    return render(BACKEND_MESSAGES, code, **params)


def all_messages() -> dict[str, str]:
    """Return core and backend templates together (exported by ``make schemas``)."""
    overlap = set(CORE_MESSAGES) & set(BACKEND_MESSAGES)
    if overlap:
        raise ValueError(f"message codes defined twice: {sorted(overlap)}")
    return dict(sorted({**CORE_MESSAGES, **BACKEND_MESSAGES}.items()))


def messages_json() -> str:
    """Return :func:`all_messages` as the JSON text of ``docs/schemas/messages.json``."""
    return json.dumps(all_messages(), indent=2, ensure_ascii=False) + "\n"
