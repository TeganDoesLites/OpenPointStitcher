# Check wall thickness

Where several scans saw the same wall, a good layout puts their copies of it on top of each other, so the wall reads thin. This check measures, on every point of the saved placement, how thick each wall reads.

## Running it

Press **Run** and pick **Check wall thickness (inches)**, or pick it in the Measure menu. It saves the placement first, moves nothing, and reports in the Messages tab.

## Reading it

- A summary: how many walls, how thick a typical one reads, the worst tenth, and how many are over 2, 4 and 6 inches.
- **Under 2 inches** is one sheet you can draw on. A thick band means the scans disagree.
- The thickest walls are listed with where they are, how long, how thick, and which scan is off and by how much.
- Scans that may be bent are named.
- The full list goes to a file in the project's reports folder; the messages give its name.

## How it measures

Each face of a wall is measured on its own: the side a scan saw is read from the floor just behind the wall, so a wall seen from two rooms gives two readings, one per face, plus the distance between its two faces (which includes the wall itself). Furniture and clutter in front of a wall are left out first.

## It also sets the wall thickness for settling

From walls seen from both sides whose scans agree, it saves this project's typical wall thickness. [Settle to measurements](help:settle-measurements) then keeps the two sides of a wall that far apart. Until this check has run, settling uses 11 cm (4.3 in).
