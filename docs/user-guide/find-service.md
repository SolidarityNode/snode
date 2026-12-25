# Find a service

> Describes platform version **0.1.0**.

**Find a service** answers three questions for one service: which facilities offer it, how long it takes to reach each of them from a chosen place, and which is the nearest one that is open now. It uses the **active data version** only, never a scenario.

## How to use it

1. Open **Find a service** in the menu.
2. Choose the **Service**, the **Starting place** (a spatial unit of your municipality) and **How you travel** (walking or car).
3. The **Day** and **Time** start as now. Change them to ask for another moment, or press **Use the current day and time**.

## What you see

![Find a service: the map, the suggested facility and the table](../uat/screenshots/01-platform/20-find-service.png)

- **A sentence** with the suggested facility and its travel time, for example "Suggested: Community centre 1, 30 min (walking)." When no facility qualifies, the sentence says so.
- **The map**: the spatial units, the road network, the starting place outlined with its starting point (the dot from which travel times are measured), the **quickest route** to the suggested facility in yellow (the suggested facility is yellow too), and the facilities that offer the service. The suggested one is highlighted; a closed one is grey.
- **The table**: each facility with its travel time, whether it is open at the chosen time ("open", "closed" or "opening hours not given") and the opening hours of the service there. A facility that cannot be reached on the network says so.

## What the numbers mean

- The **suggested facility** is the nearest one that is not closed. A facility is closed when the service you chose is closed there, even if the facility is still open for other services. Without opening hours in the data, it is not treated as closed.
- **Travel times** are the shortest times on the network by the chosen way of travel, the same as in the baseline of a run. They do not include waiting.
- **Opening hours** are the weekly hours of the service at each facility. When the data give none for the service, the hours of the facility are used; without either, the facility is listed as "opening hours not given". Public holidays are not included. A package or a facility import without opening hours for a facility gives a warning. A package also gives a warning when a service is open while its facility is closed.
- Nothing about you is sent or stored: no address, only the service, the starting place, the way of travel and the day and time.
