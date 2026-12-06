# For municipalities

SolidarityNode helps the social services of a municipality see **who can reach which service, and where the gaps are**, and test a change before making it. It is open-source software: free to use, with no licence fees.

## What you get

- **A map of your area** with the facilities of each service, the population and the road network, and the quality of every dataset.
- **"What if" scenarios**: for example, a facility closes, a team gets one more person, or a new facility opens. You run the scenario and compare it with the current situation.
- **Results per local community, population group and service**, each with its uncertainty, as maps and tables you can export.
- **Your data stays with you.** The platform runs in the municipality's own installation.

## What it does not do yet

- **There are no research results yet.** Today the platform runs a test model that only checks that everything works. The first method (accessibility and capacity) is being added, first on test data and then in a first municipality ([roadmap](roadmap.md)).
- **It is not ready for everyday production use.** It is meant for testing and pilots for now.
- **It does not replace professional judgement.** It gives estimates with their uncertainty, to support decisions.

## What data is needed, and who prepares it

A municipality does not collect its data alone. A central installation, the **hub**, prepares a **data package** for each municipality from open sources:

- boundaries and population of local communities, from the census;
- the road and walking network, from OpenStreetMap;
- the facilities of each service, from public registers.

The municipality checks and completes the details of its facilities: places, staff hours and opening hours. **No personal data is needed.**

## How a municipality joins

1. **Get in touch** (see below).
2. **The hub brings the municipality in**: it gathers the open data and imports the facilities ([Hub](user-guide/hub.md)).
3. **The municipality receives its first data package** ([Working with the hub](user-guide/hub-updates.md)).
4. **The administrator sets up the installation and the users** ([First steps for the municipal administrator](user-guide/onboarding.md)).
5. **Staff start using it**, with the [user guide](user-guide/index.md).

## Privacy

- The platform works **without personal data of residents**: it uses counts and open data, never names or addresses.
- The municipality's data stays in its own installation. Anonymous totals are shared with the hub only if the municipality chooses to.
- Staff who use the platform sign in with their work e-mail address. The address is stored only for sign-in and is shown only to administrators.
- Recording service requests is planned for later, anonymous by design, and only after the privacy rules (minimum counts, retention) are decided.

## Get in touch

Requests from municipalities will be accepted **once the platform has its first analysis method**, for the accessibility and capacity of services. The [News](news/index.md) page will say when.
