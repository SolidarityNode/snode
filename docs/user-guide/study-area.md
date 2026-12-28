# Study area

> Describes platform version **0.1.0**.

The **Study area** page shows the **active data version** (ενεργή έκδοση δεδομένων): the spatial units, facilities and road network that new scenarios and runs use.

![The Study area page with the demo data 1.0.0](../uat/screenshots/01-platform/02-study-area.png)

## What you see

- **Header line**: data package, version and date, for example "Data package demo-study-area-a, version 1.0.0 (2026-11-24). Synthetic data."
- **Map**:
    - **spatial units of the municipality** (solid outline) belong to your municipality; results are reported for them;
    - **spatial units of a neighbouring municipality** (grey, dashed) belong to neighbouring municipalities; they are there so that people served across the boundary are counted, and no results are reported for them;
    - **facilities** (dots), **network edges** (lines) and **network nodes** (small dots);
    - **public transport**: stops (white dots ringed in green) and lines (green dashes, drawn from stop to stop);
    - **steps**: an edge drawn as short thick rungs is a flight of steps on foot; people who cannot climb steps cannot use it;
    - **slope**: the details of an edge give its slope and its walking time on flat ground; the travel times of the results add the slope;
    - **zones for traffic and parking**, when the data package has them: an outline per zone, red and solid for urban, orange and dashed for peri-urban, green and dotted for rural. Traffic slows car trips more in towns, and parking takes longer there;
    - **quality patterns**: hatched = estimated, dotted = open data, plain = verified by the municipality;
    - **purple outline**: edge-effect warning ([FAQ](faq.md#what-is-the-edge-effect));
    - a closed facility stays on the map, white with a dashed ring, for history.
- **Selected feature**: click a spatial unit, facility, edge or node on the map (or in **Features (text list)**) to see its details: municipality, role (of the municipality or of a neighbouring municipality), quality, valid from and to, for spatial units the number of residents (all residents and per group; groups may overlap), and for facilities the services with their capacity inputs: places, staff, staff hours per week, opening hours (with the hours per week), the declared maximum per week where there is one, and the services delivered per week; each input says where it comes from (declared by the municipality, facility data, regulatory data or an expert estimate). The services delivered per week are a check, not capacity. A facility shows its opening hours for each day of the week, with the days it is closed. A node shows its elevation in metres; an edge says whether it has steps on foot; a spatial unit, facility or edge names its zone type for traffic and parking; a stop shows its name.
- **What limits the capacity**: under the details of a facility, for each service, what sets the limit on what it can offer in a week: places, staff hours or opening hours. For example "Limited by staff hours in 65 % of the draws": the values are uncertain, so the limit may differ from draw to draw. Next to it is the least reliable source among the inputs used. A warning asks you to check the data when the facility delivers more services per week than its capacity, with the share of the draws where this happens. All this comes from the latest finished [run](run.md) of the current situation on these data; without one, the page says so.
- **Legend**: every symbol in words.
- **Public transport**: each line with its stops, the days it runs and its trips a week, for example "Line 2: A4 – A5 – A6 – Service desk 2 – A3. Runs: Mon, Wed, Fri. 12 trips a week." Without a timetable in the data package, the page says so: people without a car then walk.
- **Data coverage per municipality and layer**: for each municipality and layer (boundaries, population, network, facilities, public transport) whether data is verified, open data, estimated or **missing**.
- **Package changelog** and the **processing notes** (DP-NNN) behind the data, and **Licences and attribution per layer**.

## Keyboard and language

- Press **Tab** until the map has a blue focus frame, then use the arrow keys and `+` / `-` to pan and zoom.
- Every map item is also in **Features (text list)**, so nothing needs a mouse.
- Ελληνικά: the same page in Greek ("φαινόμενο ορίου" for the edge effect).

![The Study area page in Greek](../uat/screenshots/01-platform/03-study-area-greek.png)

## After a data update

When an administrator imports a new data version, this page shows it at once. In the demo, version 1.1.0 adds facility F4 in the neighbouring municipality (so the edge-effect warning disappears) and closes F3.

![The Study area page with data 1.1.0](../uat/screenshots/01-platform/13-study-area-1-1-0.png)

More: [Data packages and updates](data-updates.md).
