# Data sources

Every third-party dataset used by SolidarityNode is listed here with its licence and required attribution (AGENTS.md "Data and privacy rules"). Real data is **never** committed to the repository; only synthetic data lives under `data/synthetic/` and `core/tests/fixtures/`. Choice of sources: ADR 0009.

| Source | Provider | Licence | Required attribution | Use in SolidarityNode | Added |
| --- | --- | --- | --- | --- | --- |
| Common passwords list (`backend/src/solidaritynode_backend/resources/common_passwords.txt`) | SecLists, `Passwords/Common-Credentials/100k-most-used-passwords-NCSC.txt` (https://github.com/danielmiessler/SecLists), downloaded 2026-11-25, filtered to 12+ characters | MIT (Copyright (c) 2018 Daniel Miessler) | MIT notice kept in the file header | Refusing common passwords (ADR 0015); not geodata, never shown to users | 2026-11-25 |
| OpenStreetMap standard tile layer (basemap only, when `SOLIDARITYNODE_BASEMAP=osm`) | OpenStreetMap Foundation | Tiles: CC BY-SA 2.0; data: ODbL 1.0 | "© OpenStreetMap contributors", linked to https://www.openstreetmap.org/copyright (shown on every map) | Background tiles in the browser; no OSM data is stored or processed. Light interactive use within the OSMF tile usage policy; set `blank` for offline use or heavy traffic | 2026-11-25 |
| GHS-SMOD R2023A, degree of urbanisation grid, 1 km (planned: not downloaded yet) | European Commission, Joint Research Centre (https://human-settlement.emergency.copernicus.eu/download.php) | CC BY 4.0 | "© European Union", citing the reference publication of the latest GHSL release (https://doi.org/10.1080/17538947.2024.2390454; https://human-settlement.emergency.copernicus.eu/GHSLhowToCite.php) | Default source of the zone type layer (urban, peri-urban, rural) for traffic and parking (OQ-54) | 2026-12-11 |

## Real open data stays local

Open datasets planned for the first application (OpenStreetMap, ELSTAT population, a DEM,
GTFS public transport feeds) will be **downloaded to `data/local/` by scripts in later
tickets**. `data/local/` is git-ignored: nothing in it is ever committed. Each downloaded source
gets a row in the table above and each processed dataset a `DP-NNN` note in
[`docs/data-processing/`](data-processing/README.md). No real data has been downloaded yet.

The synthetic demo dataset (`data/synthetic/demo/`, DP-001) and the demo packages built from it (`data/synthetic/packages/`, DP-002) use no third-party source.

How to add a source:

1. Check that the licence allows our use (and redistribution of derived results, if any).
2. Add a row with the exact attribution text and a link to the licence.
3. Show the attribution wherever the data is displayed (for example map attributions in the frontend).
4. Note any share-alike obligations for derived data (for example ODbL for OpenStreetMap).
