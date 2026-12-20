"""The generated scans with known ground truth, and the check of a merged file read back from disk."""

import glob
import os

from folders import FIXTURES

# Three synthetic scans with known ground truth.
FIXTURE_DIR = os.path.join(FIXTURES, "acceptance_synth")


def _fixture_files() -> list[str]:
    return sorted(glob.glob(os.path.join(FIXTURE_DIR, "*.pts")))


def _validate_output(path: str, expected_n_points: int) -> list[str]:
    """Check a merged file: exact point count, colour present, index-aligned, not uniform.
    Returns problem strings (empty means clean) so the canary test can reuse it."""
    from open_point_stitch.pts_file import read_pts

    problems = []
    try:
        merged = read_pts(path)
    except Exception as exc:  # noqa: BLE001 - "does not parse" is itself a result to report
        return [f"did not parse back through our own reader: {type(exc).__name__}: {exc}"]

    if merged.n_points != expected_n_points:
        problems.append(
            f"{merged.n_points:,} points, expected exactly {expected_n_points:,} - "
            f"something thinned or dropped points, or added some that should not be there"
        )
    if merged.colors is None:
        problems.append("no colour in the output at all")
    elif merged.colors.shape[0] != merged.n_points:
        problems.append(
            f"colour array has {merged.colors.shape[0]} rows for {merged.n_points} points "
            f"- not index-aligned to the coordinates"
        )
    elif merged.colors.std() < 0.01:
        # Scan.colors is 0..1 float; near-zero spread means stripped or zeroed colour.
        problems.append(
            f"colour has almost no variance (std={merged.colors.std():.4f}) - "
            f"looks stripped or zeroed, not merely coincidentally uniform"
        )
    return problems
