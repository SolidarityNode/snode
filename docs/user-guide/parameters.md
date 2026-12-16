# Parameters

**Parameters** shows the values the Paper 1 model draws from: the time limits of trips, demand rates, shares of residents with a car, productivity, availability and the rest. They come from the data package, and your installation may change any of them.

> The demo values are placeholders: they show how the page works, not real figures.

## Read the values

Each row says what the value applies to (a group, a service, a mode) and gives its **most likely value with its range**: 9 times in 10 the value drawn lies in that range. **In the data package** says the package's value in words. A row you changed is marked **local change**, with your value and its source.

A range given by an expert is kept as the expert said it, and widened when the runs draw it, because experts' ranges are usually too narrow. The row **Widening of expert ranges** gives the factor (2.4 unless your installation changes it). The range shown is the one drawn, with a note under it; **In the data package** keeps what the expert said.

The line **Version in use** names the set the runs use, for example `demo-study-area-a 1.0.0+local.1`: the package version, then the number of your changes (`+local.0` when there are none). Every run records it under **Reproducibility**.

## Change a value

Analysts and administrators click **Change** on a row. The form asks **how you know the value**, never a statistical term:

- **I know the exact value**: one number.
- **Lowest, most likely and highest value**: three numbers.
- **Counted: how many of how many**: for shares only, for example 150 of 400 residents.
- **Measured: typical value and how much it varies**: for measured quantities only, such as times.

Shares are typed as percentages. As you type, a sentence says what the numbers mean, for example "Most likely about 20 min; 9 times in 10 between 16.9 min and 23.2 min". Give the **source** of the value; tick **Computed from our own operation data** when it comes from your installation's records.

**Save as a new version** keeps every earlier version: the list **History of changes** shows them. **Undo my change** goes back to the package's value, as a new version too. Nothing in the data package ever changes.

A run uses the newest version. A change that only corrects the source text does not change what is drawn, so running the same scenario again reuses the earlier result.

## After a data update

Your changes stay when a new data package version is activated. If the package's value of a row you changed is now different, or gone, or the row names something the new data no longer have, a box **After the data update** lists it with the package's value now. **Remove my change** drops it; **Keep my changes as they are** keeps them all. A change that names something the data no longer have does not apply until you remove it.
