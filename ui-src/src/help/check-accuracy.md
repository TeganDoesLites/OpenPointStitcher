# Check accuracy

The **check accuracy** button in the Measurements tab says how close the layout is to your tape measurements, without letting the settle mark its own work.

## The two readings

For every measurement between walls of two different scans it gives two readings:

- **as placed**: the layout against the tape right now.
- **left out of the settle**: it settles the scans to every other measurement and then reads this one.

The second is the honest figure: it shows how well the layout predicts a distance it was never told.

## The figures

It reports the median difference, the distance 90% of measurements are within, and how many are within a quarter inch (6.35 mm). It needs at least two measurements between scans to leave one out.

It moves nothing. The line updates by itself when a measurement changes; after moving scans, press it again.

## Elsewhere

- The status bar shows the same figures live as you move scans. See [The status bar](help:status-bar).
- Each alignment run's saved report includes the same check.
- From the command line: `.\stitch.ps1 accuracy "My Project"`.
