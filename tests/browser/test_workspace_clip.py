"""Browser tests: Clipping the view by slice and by box."""

from __future__ import annotations

import math
import re

from helpers import (
    LOAD_TIMEOUT_MS,
    _assert_finite,
    _canvas_rect,
    _clip_on,
    _goto,
    _pose,
    _reload,
    _select_scan_row,
    _to_viewport,
)


def test_react_clip_sliders_all_visible_and_independent(page):
    """All three clip edge sliders are visible at once, and dragging one axis's slider changes only that axis, in the JS
    model and with a real mouse drag. Persistence is covered by test_clip_state_survives_a_reload."""
    _goto(page)
    _clip_on(page)
    for axis in ("x", "y", "z"):
        page.wait_for_function(
            f"() => document.querySelectorAll('#rc-clip-{axis}-root [role=slider]').length === 2",
            timeout=LOAD_TIMEOUT_MS,
        )
    # All three visible at once, unlike the old #clipAxisSeg tab widget -
    # the actual point of "nothing to switch between."
    for axis in ("x", "y", "z"):
        box = page.locator(f"#rc-clip-{axis}-root").bounding_box()
        assert box and box["width"] > 0, f"#rc-clip-{axis}-root has no visible size"

    before = {
        ax: dict(page.evaluate(f"() => ({{on: clip.{ax}.on, lo: clip.{ax}.lo, hi: clip.{ax}.hi}})")) for ax in "xyz"
    }

    z_thumbs = page.locator("#rc-clip-z-root [role=slider]")
    thumb_box = z_thumbs.first.bounding_box()
    assert thumb_box, "could not find Z's own slider thumb to drag"
    # Z is mounted vertical (orientation="vertical") - drag along Y, not X.
    page.mouse.move(thumb_box["x"] + thumb_box["width"] / 2, thumb_box["y"] + thumb_box["height"] / 2)
    page.mouse.down()
    page.mouse.move(thumb_box["x"] + thumb_box["width"] / 2, thumb_box["y"] + thumb_box["height"] / 2 - 60, steps=8)
    page.mouse.up()
    page.wait_for_timeout(200)

    after = {
        ax: dict(page.evaluate(f"() => ({{on: clip.{ax}.on, lo: clip.{ax}.lo, hi: clip.{ax}.hi}})")) for ax in "xyz"
    }
    assert after["z"] != before["z"], f"dragging Z's slider did not change clip.z: {before['z']} -> {after['z']}"
    assert after["x"] == before["x"], f"dragging Z's slider also changed clip.x: {before['x']} -> {after['x']}"
    assert after["y"] == before["y"], f"dragging Z's slider also changed clip.y: {before['y']} -> {after['y']}"

    # The checkbox writes the state and does not keep keyboard focus (which would swallow hotkeys).
    x_checkbox = page.locator("#rc-clip-x-root input[type=checkbox]")
    x_on_before = page.evaluate("() => clip.x.on")
    x_checkbox.click()
    x_on_after = page.evaluate("() => clip.x.on")
    assert x_on_after != x_on_before, f"clicking X's checkbox did not toggle clip.x.on: stayed {x_on_before}"
    active_tag = page.evaluate("() => document.activeElement.tagName")
    page.keyboard.press("h")  # an unrelated hotkey - must still fire
    heatmap_on = page.evaluate("() => $('cbHeatmap').checked")
    assert heatmap_on, f"'h' hotkey did not fire after clicking X's clip checkbox (focus stuck on {active_tag!r})"
    page.keyboard.press("h")  # restore
    x_checkbox.click()  # restore
    # A hotkey saves the view state with the project; press one more pair so the saved state is the restored one, not
    # X switched on (a later test in this shard would start with the X slice on).
    page.keyboard.press("h")
    page.keyboard.press("h")
    page.wait_for_timeout(500)

    print(
        f"    Z drag changed clip.z {before['z']} -> {after['z']}, X/Y untouched; "
        f"X checkbox toggled clip.x.on {x_on_before} -> {x_on_after} without stranding hotkeys"
    )


def _points_bbox_in_band(page, scan_i, target_h, band):
    """Screen box of the points of scan scan_i inside a height band, via xyAt(s, k). Fails if any corner is not finite,
    rather than passing a NaN box to the mouse API."""
    box = page.evaluate(
        """(args) => {
            const s = S.find(x => x.i === args.i);
            const idxs = [];
            for (let k = 0; k < s.h.length; k++) {
                if (Math.abs(s.h[k] - args.h) <= args.band) idxs.push(k);
            }
            if (!idxs.length) return null;
            const sample = idxs.length > 300
                ? idxs.filter((_, i) => i % Math.ceil(idxs.length / 300) === 0) : idxs;
            let x0=1e9, y0=1e9, x1=-1e9, y1=-1e9;
            for (const k of sample) {
                const g = place(s, xyAt(s, k));
                const p = proj(g[0], g[1], s.h[k] + s.dz);
                x0 = Math.min(x0, p[0]); y0 = Math.min(y0, p[1]);
                x1 = Math.max(x1, p[0]); y1 = Math.max(y1, p[1]);
            }
            return {x0, y0, x1, y1, n: sample.length};
        }""",
        {"i": scan_i, "h": target_h, "band": band},
    )
    # None (nothing in this band) is legitimate and checked by the caller; a non-finite box is not.
    if box is not None:
        _assert_finite(f"_points_bbox_in_band(scan_i={scan_i})", x0=box["x0"], y0=box["y0"], x1=box["x1"], y1=box["y1"])
    return box


def _set_clip(page, axis, lo_cm, hi_cm, on=True):
    """Set one clip band on the shared `clip` state, then redraw."""
    page.evaluate(
        "(a) => { clip[a.ax].lo = a.lo; clip[a.ax].hi = a.hi; clip[a.ax].on = a.on; if (a.on) clipMasterOn = true; draw(); }",
        {"ax": axis, "lo": int(lo_cm), "hi": int(hi_cm), "on": on},
    )


def test_clip_range_reaches_below_zero_on_the_real_venue(page):
    """The Z clip range comes from the real scans and the Z slider uses the same bounds."""
    _goto(page)
    _clip_on(page)
    page.wait_for_function("() => clip.z.rangeMin != null && clip.z.rangeMax != null", timeout=LOAD_TIMEOUT_MS)
    lo, hi = page.evaluate("() => [clip.z.rangeMin, clip.z.rangeMax]")
    assert lo < 0 < hi, f"expected the real venue's Z range to straddle zero, got [{lo}, {hi}] (cm)"
    page.wait_for_function(
        "() => document.querySelectorAll('#rc-clip-z-root [role=slider]').length === 2", timeout=LOAD_TIMEOUT_MS
    )
    page.wait_for_timeout(150)  # one frame for the slider to read the real bounds
    mins = page.evaluate(
        "() => [...document.querySelectorAll('#rc-clip-z-root [role=slider]')].map(e => +e.getAttribute('aria-valuemin'))"
    )
    maxs = page.evaluate(
        "() => [...document.querySelectorAll('#rc-clip-z-root [role=slider]')].map(e => +e.getAttribute('aria-valuemax'))"
    )
    assert mins == [lo, lo] and maxs == [hi, hi], (
        f"Z slider bounds {mins}/{maxs} disagree with clip.z range [{lo}, {hi}]"
    )
    print(f"    clip range [{lo / 100:.2f}, {hi / 100:.2f}] m, and the Z slider's own bounds match it")


def test_clip_vertical_thumbs_cannot_cross(page):
    """Dragging the lower edge past the upper one clamps instead of crossing, and leaves the upper edge put."""
    _goto(page)
    _clip_on(page)
    page.wait_for_function(
        "() => document.querySelectorAll('#rc-clip-y-root [role=slider]').length === 2", timeout=LOAD_TIMEOUT_MS
    )
    page.wait_for_function("() => clip.y.rangeMin != null", timeout=LOAD_TIMEOUT_MS)
    lo_min, hi_max = page.evaluate("() => [clip.y.rangeMin, clip.y.rangeMax]")
    mid = (lo_min + hi_max) // 2
    _set_clip(page, "y", mid - 600, mid + 600, on=True)
    page.wait_for_timeout(150)  # the slider re-reads the state on the next frame

    thumbs = page.locator("#rc-clip-y-root [role=slider]")
    track_box = page.locator("#rc-clip-y-root .clipTrack").bounding_box()
    lower = thumbs.first.bounding_box()
    assert lower and track_box, "could not find Y's own slider thumbs"
    cx = lower["x"] + lower["width"] / 2
    page.mouse.move(cx, lower["y"] + lower["height"] / 2)
    page.mouse.down()
    page.mouse.move(cx, track_box["y"] + 2, steps=10)  # all the way to the TOP, far past the upper edge
    page.mouse.up()
    lo, hi = page.evaluate("() => [clip.y.lo, clip.y.hi]")
    assert lo <= hi, f"dragging the lower edge past the upper one crossed the band: lo={lo} hi={hi}"
    assert hi == mid + 600, f"the upper edge moved when only the lower one was dragged: hi={hi}"
    page.evaluate("() => { clip.y.on = false; }")
    print(f"    lower edge dragged to the top clamped at the upper edge: lo={lo} hi={hi}")


def test_clip_sliders_are_long_keep_a_thin_slice_and_step_like_a_ct_scan(page):
    """Clip slice controls."""
    _goto(page)
    _clip_on(page)
    page.wait_for_function("() => clip.y.rangeMin != null && clip.x.rangeMin != null", timeout=LOAD_TIMEOUT_MS)
    stage = page.locator("#stage").bounding_box()
    for axis, edge in (("x", stage["width"]), ("y", stage["height"]), ("z", stage["height"])):
        track = page.locator(f"#rc-clip-{axis}-root .clipTrack").bounding_box()
        along = track["width"] if axis == "x" else track["height"]
        assert along >= 0.5 * edge, f"the {axis.upper()} slider is {along:.0f} px along a {edge:.0f} px edge"

    lo_min, hi_max = page.evaluate("() => [clip.y.rangeMin, clip.y.rangeMax]")
    mid = (lo_min + hi_max) // 2
    _set_clip(page, "y", mid - 300, mid + 300, on=True)
    page.wait_for_timeout(150)
    thumbs = page.locator("#rc-clip-y-root [role=slider]")
    upper = thumbs.nth(1).bounding_box()
    cx = upper["x"] + upper["width"] / 2
    page.mouse.move(cx, upper["y"] + upper["height"] / 2)
    page.mouse.down()
    page.mouse.move(cx, thumbs.first.bounding_box()["y"] + 40, steps=10)  # the upper end dragged far below the lower
    page.mouse.up()
    lo, hi = page.evaluate("() => [clip.y.lo, clip.y.hi]")
    assert hi - lo == 5, f"the ends came {hi - lo} cm apart, the thinnest slice is 5 cm"

    _set_clip(page, "y", mid - 100, mid + 100, on=True)
    # The slider reads the slice once a frame; on a busy test machine that took 600 ms, so wait for it, not a fixed time.
    page.wait_for_function(
        "() => document.querySelector('#rc-clip-y-root .clipBand').getBoundingClientRect().height > 10", timeout=10_000
    )
    band = page.locator("#rc-clip-y-root .clipBand").bounding_box()
    bx, by = band["x"] + band["width"] / 2, band["y"] + band["height"] / 2
    page.mouse.move(bx, by)
    page.mouse.down()
    page.mouse.move(bx, by - 30, steps=6)
    page.mouse.up()
    lo2, hi2 = page.evaluate("() => [clip.y.lo, clip.y.hi]")
    assert hi2 - lo2 == 200 and lo2 > mid - 100, f"dragging the band did not move the slice whole: {lo2}..{hi2}"

    scan_i = _select_scan_row(page, 0)
    before = _pose(page, scan_i)
    page.locator("#rc-clip-y-root .clipTrack").focus()
    page.keyboard.press("ArrowUp")
    lo3, hi3 = page.evaluate("() => [clip.y.lo, clip.y.hi]")
    assert (lo3, hi3) == (lo2 + 200, hi2 + 200), f"one arrow press should step one slice: {lo2}..{hi2} -> {lo3}..{hi3}"
    assert _pose(page, scan_i) == before, "the arrow key also moved the selected scan"
    page.evaluate("() => { clip.y.on = false; draw(); }")
    print(f"    sliders >= half their edge; thinnest slice 5 cm; band drag {lo2}..{hi2}; one arrow step {lo3}..{hi3}")


def _cursor_at(page, x, y):
    return page.evaluate("([x, y]) => getComputedStyle(document.elementFromPoint(x, y)).cursor", [x, y])


def test_slice_bars_stay_put_while_their_numbers_change(page):
    """Each slice bar's box on screen is the same whatever its readout says: short, long, negative and half
    centimetre values."""
    _goto(page)
    _clip_on(page)
    page.wait_for_function("() => clip.z.rangeMin != null && clip.x.rangeMin != null", timeout=LOAD_TIMEOUT_MS)
    before = page.evaluate("() => ['x','y','z'].map(a => [clip[a].lo, clip[a].hi])")

    def boxes():
        page.wait_for_timeout(300)
        return [page.locator(f"#rc-clip-{a}-root .clipTrack").bounding_box() for a in "xyz"]

    seen = []
    for lo, hi in ((0, 100), (-888, -111), (111, 188.5), (-1.5, 1111)):
        page.evaluate(f"() => {{ for (const a of ['x','y','z']) {{ clip[a].lo = {lo}; clip[a].hi = {hi}; }} draw(); }}")
        seen.append(boxes())
    page.evaluate(
        "v => { ['x','y','z'].forEach((a, i) => { clip[a].lo = v[i][0]; clip[a].hi = v[i][1]; }); draw(); }", before
    )
    assert all(s == seen[0] for s in seen[1:]), f"a slice bar moved when its numbers changed: {seen}"


def test_thin_slice_bar_moves_and_resizes_by_mouse_at_the_thinnest_setting(page):
    """At the thinnest setting (0.5 cm) the Z slice bar is still grabbable by mouse: dragging one end moves that end
    only (the other end's value and its cap on screen stay put), the ends never cross, the middle moves the slice at
    its thickness and the view cuts while dragging, no press jumps the slice, and the cursor over each zone says what
    it does. The three zones do not overlap."""
    _goto(page)
    _clip_on(page)
    page.wait_for_function("() => clip.z.rangeMin != null && clip.x.rangeMin != null", timeout=LOAD_TIMEOUT_MS)
    master_before = page.evaluate("() => clipMasterOn")
    page.evaluate("() => { const s = $('clipMinGap'); s.value = '0.5'; s.dispatchEvent(new Event('change')); }")
    assert page.evaluate("() => window.clipMinGapCm") == 0.5, "Settings did not offer a 0.5 cm thinnest slice"
    rmin, rmax = page.evaluate("() => [clip.z.rangeMin, clip.z.rangeMax]")
    mid = (rmin + rmax) // 2
    page.evaluate(
        f"() => {{ clip.z.lo = {mid - 10}; clip.z.hi = {mid + 10}; clip.z.on = true; clipMasterOn = true; draw(); }}"
    )
    page.wait_for_function(
        f"() => +document.querySelectorAll('#rc-clip-z-root [role=slider]')[1].getAttribute('aria-valuenow') === {mid + 10}"
    )
    track = page.locator("#rc-clip-z-root .clipTrack").bounding_box()
    cm_per_px = (rmax - rmin) / (track["height"] - 40)
    edges = page.locator("#rc-clip-z-root [role=slider]")
    band_loc = page.locator("#rc-clip-z-root .clipBand")

    def z():
        return page.evaluate("() => [clip.z.lo, clip.z.hi]")

    def drag(locator, dy):
        b = locator.bounding_box()
        x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        before = z()
        page.mouse.move(x, y)
        page.mouse.down()
        assert z() == before, f"pressing jumped the slice: {before} -> {z()}"
        page.mouse.move(x, y + dy, steps=max(2, abs(dy) // 2))
        page.mouse.up()
        page.wait_for_timeout(100)  # the bar re-reads the slice on the next frame
        return before, z()

    # The upper end dragged far down stops at the thinnest setting above the lower end, which does not move.
    (lo0, _), (lo, hi) = drag(edges.nth(1), 300)
    assert lo == lo0, f"dragging the upper end moved the lower end: {lo0} -> {lo}"
    assert hi - lo == 0.5, f"the slice came down to {hi - lo} cm, the thinnest setting is 0.5 cm"

    # At 0.5 cm the upper cap, middle and lower cap are separate, each at least 10 px long, in that order.
    up_b, band, low_b = edges.nth(1).bounding_box(), band_loc.bounding_box(), edges.nth(0).bounding_box()
    assert up_b["y"] + up_b["height"] <= band["y"] + 0.5 and band["y"] + band["height"] <= low_b["y"] + 0.5, (
        f"grab zones overlap: upper {up_b}, middle {band}, lower {low_b}"
    )
    assert min(up_b["height"], band["height"], low_b["height"]) >= 10, (
        f"a grab zone is too short: upper {up_b['height']}, middle {band['height']}, lower {low_b['height']}"
    )
    bx = band["x"] + band["width"] / 2
    cursors = [
        _cursor_at(page, bx, up_b["y"] + up_b["height"] / 2),
        _cursor_at(page, bx, band["y"] + band["height"] / 2),
        _cursor_at(page, bx, low_b["y"] + low_b["height"] / 2),
    ]
    assert cursors == ["ns-resize", "move", "ns-resize"], f"cursors on upper end, middle, lower end: {cursors}"

    # Each end, dragged out then back, moves that end only: the other end's value and cap stay exactly put.
    steps = []
    for which, out in ((0, 15), (1, -15)):
        other = edges.nth(1 - which)
        other_box = other.bounding_box()
        (lo0, hi0), (lo1, hi1) = drag(edges.nth(which), out)
        fixed0, fixed1 = (hi0, hi1) if which == 0 else (lo0, lo1)
        assert fixed1 == fixed0, f"dragging end {which} moved the other end: {lo0}..{hi0} -> {lo1}..{hi1}"
        assert (hi1 - lo1) - (hi0 - lo0) >= 15 * cm_per_px - 0.5, (
            f"end {which} dragged out 15 px: {lo0}..{hi0} -> {lo1}..{hi1}"
        )
        assert other.bounding_box() == other_box, f"the other end's cap moved on screen while end {which} was dragged"
        _, (lo2, hi2) = drag(edges.nth(which), -out)
        assert abs(lo2 - lo0) <= 0.5 and abs(hi2 - hi0) <= 0.5, (
            f"end {which} out and back: {lo0}..{hi0} -> {lo1}..{hi1} -> {lo2}..{hi2}"
        )
        steps.append(f"{lo0}..{hi0}->{lo1}..{hi1}->{lo2}..{hi2}")

    # The middle moves a 0.5 cm slice at its thickness, and the view cuts while the mouse is still down.
    page.evaluate(f"() => {{ clip.z.lo = {mid}; clip.z.hi = {mid} + 0.5; draw(); }}")
    page.wait_for_function(
        f"() => +document.querySelectorAll('#rc-clip-z-root [role=slider]')[0].getAttribute('aria-valuenow') === {mid} && +document.querySelectorAll('#rc-clip-z-root [role=slider]')[1].getAttribute('aria-valuenow') === {mid} + 0.5"
    )
    bar = band_loc.bounding_box()
    x, y = bar["x"] + bar["width"] / 2, bar["y"] + bar["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    shots, slices = [], []
    for k in (1, 2):
        page.mouse.move(x, y - 30 * k, steps=10)
        page.wait_for_timeout(150)
        slices.append(z())
        shots.append(page.locator("#cv").screenshot())
    page.mouse.up()
    assert all(b - a == 0.5 for a, b in slices), f"dragging the middle changed the thickness: {slices}"
    assert slices[0][0] > mid and slices[1][0] > slices[0][0], (
        f"dragging the middle up did not move the slice: {slices}"
    )
    assert shots[0] != shots[1], "the points drawn did not change while the slice was dragged"

    # A horizontal slider's ends get the left-right cursor.
    xcap = page.locator("#rc-clip-x-root [role=slider]").first.bounding_box()
    xc = _cursor_at(page, xcap["x"] + xcap["width"] / 2, xcap["y"] + xcap["height"] / 2)
    assert xc == "ew-resize", f"cursor on the X bar's end: {xc}"

    page.evaluate(f"() => {{ clip.z.on = false; clipMasterOn = {str(master_before).lower()}; draw(); }}")
    page.evaluate("() => { const s = $('clipMinGap'); s.value = '5'; s.dispatchEvent(new Event('change')); }")
    page.wait_for_timeout(700)  # the setting is saved with the project half a second after a change
    print(
        f"    thinnest 0.5 cm reached by mouse ({cm_per_px:.2f} cm/px); one end only, out and back {steps}; "
        f"middle drag {slices}, view redrawn mid-drag"
    )


def test_clip_bounded_region_works_outside_plan_view(page):
    """A Z clip band bounds a link region drawn in Iso view."""
    _goto(page)
    scan_i = _select_scan_row(page, 0)
    page.locator('[data-view="iso"]').click()
    bands = page.evaluate("(i) => S.find(x => x.i === i).bands", scan_i)
    assert bands, "selected scan reports no floor-height bands to build a clip test around"
    target_h = max(bands, key=lambda b: b["n"])["h"]
    band = 0.15  # metres either side - matches the clip band set below

    # Must be computed after switching to Iso: proj() depends on the camera.
    box = _points_bbox_in_band(page, scan_i, target_h, band)
    assert box and box["n"] >= 4, (
        f"could not find enough of the selected scan's own points within "
        f"{band}m of height {target_h}m to draw a region ({box})"
    )

    page.locator('[data-tool="anchor"]').click()
    _set_clip(page, "z", round((target_h - band) * 100), round((target_h + band) * 100), on=True)
    assert page.evaluate("() => clipAxisActive('z')"), "Z clip did not turn on"
    assert page.evaluate("() => view") == "iso", "clipping must not have changed the camera view"

    # Over the middle half of those points: a band as wide as the room reaches under the slice sliders at the edges.
    rect = _canvas_rect(page)
    qx, qy = (box["x1"] - box["x0"]) / 4, (box["y1"] - box["y0"]) / 4
    x0, y0 = _to_viewport(rect, (box["x0"] + qx, box["y0"] + qy))
    x1, y1 = _to_viewport(rect, (box["x1"] - qx, box["y1"] - qy))
    page.mouse.move(x0, y0)
    page.mouse.down()
    page.mouse.move(x1, y1, steps=6)
    page.mouse.up()

    status = page.locator("#out").input_value()
    m = re.search(
        r"clip-bounded: z ([\-\d.]+) to ([\-\d.]+) m of the hits; active band\(s\): "
        r"Z ([\-\d.]+) to ([\-\d.]+) m",
        status,
    )
    assert m, f"no clip-bounded region reported in the status log (still in Iso view): {status!r}"
    z_min, z_max, band_lo, band_hi = (float(v) for v in m.groups())
    eps = 1e-6
    assert band_lo - eps <= z_min <= band_hi + eps, f"collected z_min {z_min} outside band [{band_lo}, {band_hi}]"
    assert band_lo - eps <= z_max <= band_hi + eps, f"collected z_max {z_max} outside band [{band_lo}, {band_hi}]"
    print(
        f"    Iso view, Z band [{band_lo:.3f}, {band_hi:.3f}] m, collected z in "
        f"[{z_min:.3f}, {z_max:.3f}] m - clipping held outside Plan"
    )

    if page.locator("#bCancelAnchor").count():
        page.locator("#bCancelAnchor").click()
    page.evaluate("() => { clip.z.on = false; clipMasterOn = false; }")
    page.locator('[data-view="plan"]').click()


def test_clip_bounded_hits_report_world_height_even_when_the_scan_is_lifted(page):
    """The z range printed for a clip-bounded region is in the same world frame as the band beside it, even after the
    scan has been lifted."""
    _goto(page)
    res = page.evaluate(r"""() => {
        const s = S.find(q => !q.deleted && q.xy && q.xy.length);
        s.dz = 1.25;                       // lift the scan; its points keep their local heights
        clipMasterOn = true; clip.z.on = true; clip.z.lo = 175; clip.z.hi = 225; draw();   // world 1.75 to 2.25 m = local 0.5 to 1.0 m
        const h = collectBoxHits(s, {x0: 0, y0: 0, x1: cv.width, y1: cv.height});
        return h ? {zmin: h.hitZMin, zmax: h.hitZMax, n: h.n} : null;
    }""")
    assert res, "no points collected from a whole-canvas box inside the band, so the check proved nothing"
    assert 1.75 - 1e-6 <= res["zmin"] and res["zmax"] <= 2.25 + 1e-6, (
        f"reported hit heights [{res['zmin']:.3f}, {res['zmax']:.3f}] m are not inside the world band [1.75, 2.25] "
        f"they were collected under: a local height is being compared to a world band"
    )
    print(
        f"    {res['n']} hits of a scan lifted 1.25 m, reported z [{res['zmin']:.3f}, {res['zmax']:.3f}] m, inside world band [1.75, 2.25]"
    )


def _shader_world(lx, ly, h, pose):
    """The point shader's placement (turn, roll, pitch, shift, lift), redone in Python so the test does not trust the
    page's copy."""
    c, s = math.cos(pose["yaw"]), math.sin(pose["yaw"])
    rx, ry = lx * c - ly * s, lx * s + ly * c
    rc, rs = math.cos(pose["roll"]), math.sin(pose["roll"])
    ry2, h1 = ry * rc - h * rs, ry * rs + h * rc
    pc, ps = math.cos(pose["pitch"]), math.sin(pose["pitch"])
    return (rx * pc + h1 * ps + pose["x"], ry2 + pose["y"], -rx * ps + h1 * pc + pose["dz"])


def test_markers_and_region_boxes_follow_a_tilted_scan(page):
    """Link and exclusion markers sit on their points and a dragged box picks the points drawn under it, with the scan
    turned, tilted and lifted; each marker hides with its own point."""
    _goto(page)
    page.locator('[data-view="side"]').click()
    res = page.evaluate(r"""() => {
        const s = S.find(q => !q.deleted && q.ready && q.xy && nPoints(q) > 1000);
        window.__markerTestKeep = [s, {x: s.x, y: s.y, yaw: s.yaw, dz: s.dz, pitch: s.pitch, roll: s.roll}];
        s.x = 3.0; s.y = -2.0; s.yaw = 0.7; s.dz = 1.06; s.pitch = 2 * Math.PI / 180; s.roll = 3 * Math.PI / 180;
        draw();
        const n = nPoints(s), ks = [0.1, 0.3, 0.5, 0.7, 0.9].map(f => Math.floor(f * n));
        const pts = ks.map(k => { const raw = rawFromLeveled(s, xyAt(s, k), s.h[k]);
            const w = anchorWorldPt(s, raw); return {lx: s.xy[k*2], ly: s.xy[k*2+1], h: s.h[k], raw, w: [w.xy[0], w.xy[1], w.z]}; });
        return {name: s.name, pose: {x: s.x, y: s.y, yaw: s.yaw, dz: s.dz, pitch: s.pitch, roll: s.roll}, pts};
    }""")
    pose, worst_old = res["pose"], 0.0
    for p in res["pts"]:
        want = _shader_world(p["lx"], p["ly"], p["h"], pose)
        got = p["w"]
        assert max(abs(a - b) for a, b in zip(want, got)) < 1e-4, f"marker at {got}, its point is drawn at {want}"
        untilted_z = p["h"] + pose["dz"]  # what the old place() + height offset gave
        worst_old = max(worst_old, abs(untilted_z - want[2]))
    assert worst_old > 0.05, f"test proves nothing: the old untilted height was only {worst_old:.3f} m off"

    # A small box around one point's drawn position must collect only points drawn inside it.
    probe = res["pts"][2]
    box = page.evaluate(
        r"""(w) => { const p = proj(w[0], w[1], w[2]);
        return {x0: p[0] - 4, y0: p[1] - 4, x1: p[0] + 4, y1: p[1] + 4}; }""",
        probe["w"],
    )
    hits = page.evaluate(
        r"""([name, box]) => { const s = S.find(q => q.name === name);
        const h = collectBoxHits(s, box); if (!h) return null;
        return h.rawHits.map(r => { const lv = leveledFromRaw(s, r); return [lv.xy[0], lv.xy[1], lv.h]; }); }""",
        [res["name"], box],
    )
    assert hits, "no points collected around a point that is drawn there"
    screen = page.evaluate(
        r"""(ws) => ws.map(w => proj(w[0], w[1], w[2]))""", [list(_shader_world(x, y, h, pose)) for x, y, h in hits]
    )
    outside = [
        sp
        for sp in screen
        if not (box["x0"] - 0.5 <= sp[0] <= box["x1"] + 0.5 and box["y0"] - 0.5 <= sp[1] <= box["y1"] + 0.5)
    ]
    assert not outside, f"{len(outside)} of {len(hits)} collected points are drawn outside the box, e.g. {outside[:2]}"

    # Each marker circle hides with its own point: a Z band keeping only some of them.
    zs = sorted(p["w"][2] for p in res["pts"])
    lo_cm, hi_cm = round((zs[0] - 0.001) * 100, 3), round((zs[2] + 0.001) * 100, 3)
    counts = page.evaluate(
        r"""([name, pts, lo, hi]) => { const s = S.find(q => q.name === name);
        const keepEx = exclusions;
        exclusions = [{id: 'exclude-test', scan: name, points: pts, centroid: pts[0], extent: [0,0,0], n_points: pts.length}];
        let n = 0; const arc = cx.arc; cx.arc = function(...a) { n++; return arc.apply(this, a); };
        const count = () => { n = 0; drawExclusions(); return n; };
        const master = clipMasterOn; clipMasterOn = true;
        clip.z.on = false; const all = count();
        clip.z.on = true; clip.z.lo = lo; clip.z.hi = hi; const some = count();
        clip.z.lo = -99900; clip.z.hi = -99800; const none = count();
        cx.arc = arc; clip.z.on = false; clipMasterOn = master; exclusions = keepEx;
        const [ks, kp] = window.__markerTestKeep; Object.assign(ks, kp); draw(); return {all, some, none}; }""",
        [res["name"], [p["raw"] for p in res["pts"]], lo_cm, hi_cm],
    )
    # Each draw is one circle per visible point plus the centre dot.
    assert counts == {"all": 6, "some": 4, "none": 0}, counts
    print(
        f"    {res['name']} turned, tilted 2/3 deg, lifted 1.06 m: markers on their points (old height up to "
        f"{worst_old * 100:.0f} cm off), {len(hits)} box hits all drawn in the box, circles {counts}"
    )


def test_link_and_exclusion_markers_hide_with_x_y_slices_and_a_hidden_scan(page):
    """Every marker circle vanishes with its point under the X and Y slices too, and all vanish when their scan is
    hidden."""
    _goto(page)
    got = page.evaluate(r"""() => {
        const s = S.find(q => !q.deleted && q.ready && q.xy && nPoints(q) > 1000);
        const n = nPoints(s), ks = [0.1, 0.3, 0.5, 0.7, 0.9].map(f => Math.floor(f * n));
        const raws = ks.map(k => rawFromLeveled(s, xyAt(s, k), s.h[k]));
        const ws = raws.map(r => anchorWorldPt(s, r));
        const keep = [anchors, exclusions, pendingAnchor, clipMasterOn, JSON.stringify(clip), s.vis];
        const other = S.find(q => q !== s && !q.deleted && q.ready);
        const member = (scan, pts) => ({scan, points: pts, centroid: pts[0], extent: [0, 0, 0], n_points: pts.length});
        let circles = 0; const arc = cx.arc; cx.arc = function(...a) { circles++; return arc.apply(this, a); };
        const count = (fn) => { circles = 0; fn(); return circles; };
        const out = {};
        const sorted = (axis) => ws.map(w => axis === 'z' ? w.z : w.xy[axis === 'x' ? 0 : 1]).sort((a, b) => a - b);
        for (const which of ['links', 'exclusions']) {
            anchors = []; exclusions = []; pendingAnchor = null;
            if (which === 'links') anchors = [{id: 'a-test', label: '', members: [member(s.name, raws), member(other.name, [rawFromLeveled(other, xyAt(other, 0), other.h[0])])]}];
            else exclusions = [{id: 'x-test', ...member(s.name, raws)}];
            const draw1 = which === 'links' ? () => drawAnchors() : () => drawExclusions();
            clipMasterOn = true; for (const a of ['x', 'y', 'z']) clip[a].on = false;
            const res = {all: count(draw1)};
            for (const a of ['x', 'y']) {
                const v = sorted(a);
                clip[a].on = true; clip[a].lo = Math.round((v[0] - 0.001) * 100); clip[a].hi = Math.round((v[2] + 0.001) * 100);
                if (clip[a].hi <= clip[a].lo) clip[a].hi = clip[a].lo + 1;
                res[a + '_some'] = count(draw1);
                clip[a].lo = -99900; clip[a].hi = -99800; res[a + '_none'] = count(draw1);
                clip[a].on = false;
            }
            s.vis = false; res.hidden = count(draw1); s.vis = keep[5];
            out[which] = res;
        }
        cx.arc = arc; [anchors, exclusions, pendingAnchor, clipMasterOn] = keep.slice(0, 4);
        Object.assign(clip, JSON.parse(keep[4])); draw();
        return out;
    }""")
    for which, r in got.items():
        assert r["all"] >= 6, (which, r)
        for a in ("x", "y"):
            assert r[f"{a}_none"] < r["all"] and r[f"{a}_some"] < r["all"], (which, a, r)
        assert r["x_none"] <= (2 if which == "links" else 0) and r["y_none"] <= (2 if which == "links" else 0), (
            which,
            r,
        )
        assert r["hidden"] <= (2 if which == "links" else 0), (which, r)
    print(f"    circles drawn per case: {got}")


def test_clip_state_survives_a_reload(page):
    """Save, reload: clip bands and on-states come back, and the edge checkboxes show them."""
    _goto(page)
    _clip_on(page)
    page.wait_for_function("() => clip.x.rangeMin != null && clip.z.rangeMin != null", timeout=LOAD_TIMEOUT_MS)
    xr, zr = page.evaluate("() => [clip.x.rangeMin, clip.z.rangeMin]")
    x_lo, x_hi, z_lo, z_hi = xr + 100, xr + 400, zr + 20, zr + 150
    _set_clip(page, "x", x_lo, x_hi, on=True)
    _set_clip(page, "z", z_lo, z_hi, on=True)
    before = page.evaluate("() => JSON.parse(JSON.stringify(clip))")

    page.locator("#bSave").click()
    page.wait_for_function("() => $('out').value.includes('saved to')", timeout=10_000)
    _reload(page)

    after = page.evaluate(
        "() => ({x: {on: clip.x.on, lo: clip.x.lo, hi: clip.x.hi}, z: {on: clip.z.on, lo: clip.z.lo, hi: clip.z.hi}})"
    )
    assert after["x"] == {"on": True, "lo": x_lo, "hi": x_hi}, f"X clip state did not survive reload: {after['x']}"
    assert after["z"] == {"on": True, "lo": z_lo, "hi": z_hi}, f"Z clip state did not survive reload: {after['z']}"
    page.wait_for_timeout(150)  # one frame for the sliders to re-read the restored state
    assert page.locator("#rc-clip-x-root input[type=checkbox]").is_checked(), (
        "X's edge checkbox did not show the restored on-state"
    )
    assert page.locator("#rc-clip-z-root input[type=checkbox]").is_checked(), (
        "Z's edge checkbox did not show the restored on-state"
    )
    print(f"    clip state before {before['x']}/{before['z']} matches after reload {after['x']}/{after['z']}")

    page.evaluate("() => { clip.x.on = false; clip.z.on = false; }")
    page.locator("#bSave").click()
    page.wait_for_function("() => $('out').value.includes('saved to')", timeout=10_000)


def test_clip_all_three_axes_together_form_a_box(page):
    """X, Y and Z bands together clip to a box, and a link region collects only inside it."""
    _goto(page)
    scan_i = _select_scan_row(page, 0)
    page.wait_for_function(
        "() => clip.x.rangeMin != null && clip.y.rangeMin != null && clip.z.rangeMin != null", timeout=LOAD_TIMEOUT_MS
    )

    bounds = {}
    for ax in ("x", "y", "z"):
        lo, hi = page.evaluate(
            "(args) => { const s = S.find(x => x.i === args.i); return scanWorldExtent(s, args.ax); }",
            {"i": scan_i, "ax": ax},
        )
        mid, half = (lo + hi) / 2, (hi - lo) * 0.2  # middle 40% of the real extent
        bounds[ax] = (mid - half, mid + half)
        _set_clip(page, ax, round((mid - half) * 100), round((mid + half) * 100), on=True)
        assert page.evaluate(f"() => clipAxisActive('{ax}')"), f"{ax} clip did not turn on"

    # Ground truth uses the stored whole-cm bounds, not the unrounded floats above.
    check = page.evaluate(
        """(args) => {
            const s = S.find(x => x.i === args.i);
            const bx=[clip.x.lo/100, clip.x.hi/100], by=[clip.y.lo/100, clip.y.hi/100], bz=[clip.z.lo/100, clip.z.hi/100];
            let mismatches = 0, insideCount = 0;
            for (let k = 0; k < s.h.length; k++) {
                const g = place(s, xyAt(s, k));
                const worldZ = s.h[k] + s.dz;
                const shouldBeInside = g[0] >= bx[0] && g[0] <= bx[1]
                    && g[1] >= by[0] && g[1] <= by[1]
                    && worldZ >= bz[0] && worldZ <= bz[1];
                const clipped = isClipped(g, worldZ);
                if (shouldBeInside === clipped) mismatches++;
                if (!clipped) insideCount++;
            }
            return {mismatches, insideCount, total: s.h.length};
        }""",
        {"i": scan_i},
    )
    assert check["mismatches"] == 0, (
        f"isClipped disagreed with the independently-computed box on {check['mismatches']} point(s)"
    )
    assert 0 < check["insideCount"] < check["total"], (
        f"box is degenerate - {check['insideCount']} of {check['total']} points inside, expected a real subset"
    )

    page.locator('[data-tool="anchor"]').click()
    rect = page.evaluate(
        "() => { const r = cv.getBoundingClientRect(); return {x:r.x, y:r.y, w:r.width, h:r.height}; }"
    )
    x0, y0 = rect["x"] + 5, rect["y"] + 5
    x1, y1 = rect["x"] + rect["w"] - 5, rect["y"] + rect["h"] - 5
    page.mouse.move(x0, y0)
    page.mouse.down()
    page.mouse.move(x1, y1, steps=6)
    page.mouse.up()

    status = page.locator("#out").input_value()
    m = re.search(r"added .+? \((\d+) points,", status)
    assert m, f"no anchor region reported in the status log: {status!r}"
    n_collected = int(m.group(1))
    assert 0 < n_collected <= check["insideCount"], (
        f"anchor collected {n_collected} points, expected 1 to {check['insideCount']} (the box's own real subset)"
    )
    assert "X " in status and "Y " in status and "Z " in status, (
        f"status line did not name all three active axes: {status!r}"
    )
    print(
        f"    box [{bounds['x']}, {bounds['y']}, {bounds['z']}] m: {check['insideCount']} of {check['total']} "
        f"points inside per isClipped, anchor collected {n_collected} through the real UI path"
    )

    if page.locator("#bCancelAnchor").count():
        page.locator("#bCancelAnchor").click()
    page.evaluate("() => { clip.x.on = false; clip.y.on = false; clip.z.on = false; }")
