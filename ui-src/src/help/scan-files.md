# Scan files the tool reads

## .pts point clouds

The tool reads `.pts` text point clouds: one point per line, with its position in metres and, usually, its colour. Vectorworks' own pages say the Nomad app produces a PTS file for point-cloud scans, and most LiDAR apps and scanner software can export this format too.

What it accepts:

- A first line with the number of points. It is read as a hint only, so a wrong or missing count does no harm.
- Lines of 3 numbers (position), 4 (position and intensity), 6 (position and colour) or 7 (position, intensity and colour).
- Comment lines starting with `;` or `#` are skipped.

Other input formats (PLY, E57, LAS/LAZ) are not read yet.

## Scans must be levelled

Every phone and tablet LiDAR app records which way is down, and the tool relies on that: it lets alignment work with four numbers per scan (position plus turn) instead of six, which is a big part of why it is reliable. On top of the phone's level, each scan is also levelled to its own floor when its preview is built; see [Floor, ceiling and stairs](help:floor-and-ceiling).

## Always full resolution

Export every scan from the app at full resolution. Do not thin, decimate or reduce it first: fewer points means the tool finds slightly different walls and floors, which can move the answer by metres.

## Your files are never changed

Importing copies each scan into the project's own folder. Your original files are never changed, moved or renamed. See [Importing scans](help:importing-scans).
