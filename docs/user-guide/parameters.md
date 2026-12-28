# Parameters

**Parameters** shows the values the accessibility model draws from: the time limits of trips, demand rates, shares of residents with a car, productivity, availability and the rest. They come from the data package, and your installation may change any of them.

> The demo values are placeholders: they show how the page works, not real figures.

## Read the values

Each row says what the value applies to (a group, a service, a mode) and gives its **most likely value with its range**: 9 times in 10 the value drawn lies in that range. **In the data package** says the package's value in words. A row you changed is marked **local change**, with your value and its source.

A range given by an expert is kept as the expert said it, and widened when the runs draw it, because experts' ranges are usually too narrow. The row **Widening of expert ranges** gives the factor (2.4 unless your installation changes it). The range shown is the one drawn, with a note under it; **In the data package** keeps what the expert said.

The line **Version in use** names the set the runs use, for example `demo-study-area-a 1.0.0+local.1`: the package version, then the number of your changes (`+local.0` when there are none). Every run records it under **Reproducibility**.

## Change a value

Analysts and administrators click **Change** on a row. The form asks **how you know the value**, never a statistical term:

- **I know the exact value**: one number.
- **Lowest, most likely and highest value**: three numbers.
- **Counted: how many of how many**: for shares only, for example 150 of 400 residents. Type whole numbers without separators: 1200, not 1,200.
- **Measured: typical value and how much it varies**: for measured quantities only, such as times.

Shares are typed as percentages. As you type, a sentence says what the numbers mean, for example "Most likely about 20 min; 9 times in 10 between 16.9 min and 23.2 min". Give the **source** of the value; tick **Computed from our own operation data** when it comes from your installation's records. That box stays ticked when you change the value again.

Saving also proposes the change to the hub, as a [submission](hub-updates.md#parameter-values). A value computed from your operation data stays in your installation: it is marked **local only** and is never sent. Every other value goes with its source, so do not write operation data in the source.

**Save as a new version** keeps every earlier version: the list **History of changes** shows them. **Undo my change** goes back to the package's value, as a new version too. Nothing in the data package ever changes.

A run uses the newest version. A change that only corrects the source text does not change what is drawn, so running the same scenario again reuses the earlier result.

## Add a more specific value

**Add a more specific value**, on any row whose parameter can apply to a part of the area, opens the same form with a choice of what the value is **only for**: a group, a service, a mode, a municipality or spatial unit, a facility or a zone type, whichever that parameter takes. For example, a walking time limit only for the social services desk.

The form says in words what the new value applies to. Where several values fit, the most specific one is used: first a value for one facility, then for a spatial unit or a municipality, then for a service, then for a group. So a time limit for one service also applies to older people at that service, even when they have a general time limit of their own.

The new value appears after the package's values of the same kind, marked **added locally**. **Undo my change** removes it.

## Change how a service works

**How each service works** lists the configuration of each service next to the package's. Analysts and administrators click **Change** and answer three questions:

- **Who goes to whom?** The residents go to the facility, or the staff go to the residents. When the staff travel, the service needs a time limit of the staff's trip on foot and by car; the form asks for them if they are missing.
- **How long is a visit, in minutes?** Only trips by public transport depend on it, and the model does not compute them.
- **What limits how many can be served?** Places, staff hours, opening hours. Each needs a **productivity** value for the service: if it is missing, add it first from a productivity row.

When a rule is broken, nothing is saved and a message names the row and says what is missing. A service whose time limits of the staff's trip come from the data package cannot be changed to one where the residents travel. The source you give appears in **History of changes**. A setting that comes from your installation's records also has the box **Computed from our own operation data**. **Undo my change** goes back to the package's configuration.

## Service search { #service-search }

At the end of the page, **Service search** holds the **default minutes to go further**: how many minutes further than the nearest facility a person accepts to go for a less burdened one, when they open [Find a service](find-service.md). Each person can change it every time they search.

Analysts and administrators type whole minutes, 0 or more, and click **Save the default**. The page says who set it and when. Until it is set it is 0, so the nearest facility is suggested.

This is not a parameter of the model: saving it changes neither **Version in use** nor any run.

## After a data update

Your changes stay when a new data package version is activated. If the package's value of a row you changed is now different, or gone, or the row names something the new data no longer have, a box **After the data update** lists it with the package's value now. If the package now has your own value as its default, the box says so. **Remove my change** drops it; **Keep my changes as they are** keeps them all. A change that names something the data no longer have does not apply until you remove it.
