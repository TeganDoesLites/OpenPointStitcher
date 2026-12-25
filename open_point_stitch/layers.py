"""Layers: named sets of scans that are meant to line up with each other, such as the floors of a building.

A placement file lists them under "layers" ([{"name", "color"}]) and each scan entry names its own under "layer".
A scan with no layer, or one naming a layer the list lacks, is in the default layer, so a file without layers is one
layer and nothing that reads it changes."""

from __future__ import annotations

from collections.abc import Iterable

DEFAULT_LAYER = "Main"


def layer_names(data: dict) -> list[str]:
    """The layers a placement file defines, in its order, after the default layer."""
    named = [str(layer.get("name", "")).strip() for layer in data.get("layers") or []]
    return [DEFAULT_LAYER] + [n for n in dict.fromkeys(named) if n and n != DEFAULT_LAYER]


def scan_layers(data: dict) -> dict[str, str]:
    """Scan name -> its layer."""
    known = set(layer_names(data))
    out = {}
    for s in data.get("scans", []):
        layer = str(s.get("layer") or DEFAULT_LAYER)
        out[s["name"]] = layer if layer in known else DEFAULT_LAYER
    return out


def linked_scan_pairs(anchors: Iterable) -> set[frozenset]:
    """Every two scans that share a drawn link (an Anchor's members)."""
    out = set()
    for a in anchors:
        names = sorted({m.scan for m in a.members})
        out.update(frozenset((x, y)) for k, x in enumerate(names) for y in names[k + 1 :])
    return out


def same_layer_pairs(
    pairs: list[tuple[int, int]], names: list[str], layer_of: dict[str, str], linked: set[frozenset] = frozenset()
) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    """(pairs kept, pairs skipped): a pair across two layers is skipped unless a drawn link joins its two scans."""
    kept, skipped = [], []
    for i, j in pairs:
        (kept if joined(names[i], names[j], layer_of, linked) else skipped).append((i, j))
    return kept, skipped


def joined(a: str, b: str, layer_of: dict[str, str], linked: set[frozenset] = frozenset()) -> bool:
    """Whether scans a and b may be compared: the same layer, or a drawn link between them."""
    return layer_of.get(a, DEFAULT_LAYER) == layer_of.get(b, DEFAULT_LAYER) or frozenset((a, b)) in linked


def joined_rule(data: dict, anchors: Iterable = ()):
    """joined() for this placement file and its drawn links, as a two-name function."""
    layer_of, linked = scan_layers(data), linked_scan_pairs(anchors)
    return lambda a, b: joined(a, b, layer_of, linked)


def mark_cross_layer(rows: list[dict], layer_of: dict[str, str]) -> list[dict]:
    """Report rows of pairs, each across two layers flagged cross_layer (only a drawn link lets such a pair run)."""
    for r in rows:
        if layer_of.get(r["source_name"], DEFAULT_LAYER) != layer_of.get(r["target_name"], DEFAULT_LAYER):
            r["cross_layer"] = True
    return rows


def layer_report(data: dict, anchors: Iterable = (), skipped: int = 0) -> dict:
    """The run report's layer section: each layer's scans, pairs skipped for crossing layers, and the drawn links
    that cross on purpose."""
    layer_of = scan_layers(data)
    cross = []
    for a in anchors:
        in_layers = sorted({layer_of.get(m.scan, DEFAULT_LAYER) for m in a.members})
        if len(in_layers) > 1:
            cross.append({"link": a.id, "scans": sorted({m.scan for m in a.members}), "layers": in_layers})
    return {
        "layers": [{"name": n, "scans": sorted(s for s, ly in layer_of.items() if ly == n)} for n in layer_names(data)],
        "n_cross_layer_pairs_skipped": skipped,
        "cross_layer_links": cross,
    }


def only_layer(placements: dict, data: dict, layer: str | None) -> dict:
    """placements cut to the scans in one layer; all of them when layer is empty."""
    if not layer:
        return placements
    layer_of = scan_layers(data)
    return {n: p for n, p in placements.items() if layer_of.get(n, DEFAULT_LAYER) == layer}
