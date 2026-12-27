"""Browser tests: The camera and what is drawn: dragging, orbiting, side view, zoom, scale bar, depth cue."""

from __future__ import annotations

import time
import urllib.parse
import pytest

from helpers import (
    WORKSPACE_URL,
    LOAD_TIMEOUT_MS,
    _assert_finite,
    _canvas_rect,
    _goto,
    _pose,
    _select_scan_row,
    _to_viewport,
    call,
)


def _hit_testable_point(page, scan_i):
    """A screen position the page's own hit() confirms resolves to scan_i. hit() samples every 3rd point and points
    are sorted by agreement, not position, so candidates are checked through hit() itself. Also skips anywhere
    gizmoHit() would catch first (a spin, not a move) and anywhere a real click would not reach #cv (checked with
    elementFromPoint)."""
    pt = page.evaluate(
        """(i) => {
            const s = S.find(x => x.i === i);
            const rect = cv.getBoundingClientRect();
            const n = nPoints(s);
            const step = Math.max(1, Math.floor(n / 60));
            for (let k = 0; k < n; k += step) {
                const g = place(s, xyAt(s, k));
                const raw = proj(g[0], g[1], s.h[k] + s.dz);
                // Round to whole CSS pixels BEFORE checking anything: a real
                // mouse event only ever lands on an integer pixel, so this is
                // what a real click will actually test, not the sub-pixel
                // float proj() happens to return. Checking the float and
                // clicking the rounded pixel let a DIFFERENT scan's point -
                // one fractionally closer once rounded - win hit()'s
                // closest-point search instead, found live (mousedown
                // started a real 'move' drag, just on the wrong scan).
                const p = [Math.round(raw[0]), Math.round(raw[1])];
                if (p[0] < 4 || p[0] > cv.width - 4 || p[1] < 4 || p[1] > cv.height - 4) continue;
                if (hit(p[0], p[1]) !== i) continue;
                if (i === sel && gizmoHit(p[0], p[1])) continue;
                if (document.elementFromPoint(rect.left + p[0], rect.top + p[1]) !== cv) continue;
                return {x: p[0], y: p[1]};
            }
            return null;
        }""",
        scan_i,
    )
    # None (no hit-testable point found) is a legitimate outcome callers
    # already handle - only a returned-but-broken point needs to fail loud.
    if pt is not None:
        _assert_finite(f"_hit_testable_point(scan_i={scan_i})", x=pt["x"], y=pt["y"])
    return pt


def test_react_scale_bar_renders_and_tracks_zoom(page):
    """The scale bar (React, mounted into #rc-scalebar-root) actually renders and updates live as cam.s changes. The
    expected label is derived independently with ScaleBar.jsx's round-length rule."""
    _goto(page)
    page.wait_for_function(
        "() => $('rc-scalebar-root') && $('rc-scalebar-root').textContent.trim().length > 0",
        timeout=LOAD_TIMEOUT_MS,
    )

    def expected_label(px_per_m):
        steps = [5, 2, 1, 0.5, 0.2, 0.1, 0.05, 0.02, 0.01]
        best, best_dist = steps[0], None
        for m in steps:
            px = m * px_per_m
            if 40 <= px <= 90:
                best = m
                best_dist = 0
                break
            dist = (40 - px) if px < 40 else (px - 90)
            if best_dist is None or dist < best_dist:
                best, best_dist = m, dist
        return f"{best} m" if best >= 1 else f"{round(best * 100)} cm"

    cam_s = page.evaluate("() => cam.s")
    label = page.locator("#rc-scalebar-root").inner_text().strip()
    assert label == expected_label(cam_s), f"cam.s={cam_s}: expected {expected_label(cam_s)!r}, got {label!r}"

    # Zoom with the wheel and check the label follows, in Plan and in Iso. The camera is orthographic, so cam.s is the
    # true scale in either view.
    for view in ("plan", "iso"):
        page.locator(f'[data-view="{view}"]').click()
        rect = _canvas_rect(page)
        page.mouse.move(rect["x"] + 300, rect["y"] + 300)
        page.mouse.wheel(0, -1500)
        page.wait_for_timeout(250)  # one rAF tick's worth of margin for the poll to catch up
        cam_s_after = page.evaluate("() => cam.s")
        label_after = page.locator("#rc-scalebar-root").inner_text().strip()
        assert label_after == expected_label(cam_s_after), (
            f"{view}: cam.s={cam_s_after}: expected {expected_label(cam_s_after)!r}, got {label_after!r}"
        )
        print(f"    {view}: cam.s={cam_s_after:.2f}px/m, scale bar reads {label_after!r}")


def test_react_zoom_slider_drags_the_view_and_tracks_the_wheel(page):
    """The zoom slider works both ways: dragging its thumb changes cam.s, and a wheel zoom afterwards shows up in the
    slider's aria-valuenow."""
    _goto(page)
    root = page.locator("#rc-zoomslider-root")
    page.wait_for_function(
        "() => document.querySelector('#rc-zoomslider-root [role=slider]') !== null",
        timeout=LOAD_TIMEOUT_MS,
    )
    slider_handle = root.locator("[role=slider]").first
    track = root.locator('[class*="Slider-track"]').first

    cam_s_before = page.evaluate("() => cam.s")
    thumb_box = slider_handle.bounding_box()
    track_box = track.bounding_box()
    assert thumb_box and track_box, "could not find the zoom slider's own thumb/track to drag"

    page.mouse.move(thumb_box["x"] + thumb_box["width"] / 2, thumb_box["y"] + thumb_box["height"] / 2)
    page.mouse.down()
    page.mouse.move(track_box["x"] + track_box["width"] * 0.85, thumb_box["y"] + thumb_box["height"] / 2, steps=8)
    page.mouse.up()
    page.wait_for_timeout(200)

    cam_s_after_drag = page.evaluate("() => cam.s")
    assert cam_s_after_drag != cam_s_before, f"dragging the zoom slider did not change cam.s: stayed at {cam_s_before}"
    slider_reports = float(slider_handle.get_attribute("aria-valuenow"))
    assert abs(slider_reports - cam_s_after_drag) < 0.01, (
        f"slider's own displayed value ({slider_reports}) disagrees with the cam.s it just set ({cam_s_after_drag})"
    )

    # The read direction: a wheel zoom must show on the slider too, proving the poll still runs after a drag.
    rect = _canvas_rect(page)  # {x, y} only - see its own definition
    page.mouse.move(rect["x"] + 300, rect["y"] + 300)
    page.mouse.wheel(0, -600)
    page.wait_for_timeout(300)
    cam_s_after_wheel = page.evaluate("() => cam.s")
    slider_after_wheel = float(slider_handle.get_attribute("aria-valuenow"))
    assert cam_s_after_wheel != cam_s_after_drag, "wheel zoom did not change cam.s at all"
    assert abs(slider_after_wheel - cam_s_after_wheel) < 0.01, (
        f"wheel changed cam.s to {cam_s_after_wheel} but the slider still reads {slider_after_wheel} - "
        f"the read-side poll looks stuck"
    )
    print(
        f"    drag: cam.s {cam_s_before:.1f} -> {cam_s_after_drag:.1f} (slider agreed); "
        f"wheel: -> {cam_s_after_wheel:.1f} (slider caught up to {slider_after_wheel:.1f})"
    )


def test_drag_moves_scan(page):
    _goto(page)
    # Navigate is the default tool and never moves a scan, so switch to Move first.
    page.locator('[data-tool="move"]').click()
    scan_i = _select_scan_row(page, 0)
    before = _pose(page, scan_i)
    pt = _hit_testable_point(page, scan_i)
    assert pt, f"could not find any point of scan {scan_i} that the page's own hit() resolves to it"
    rect = _canvas_rect(page)
    vx, vy = _to_viewport(rect, (pt["x"], pt["y"]))
    cam_s = page.evaluate("() => cam.s")  # px per metre, for predicting the expected shift

    dx_px, dy_px = 46, -31
    page.mouse.move(vx, vy)
    page.mouse.down()
    diag = page.evaluate(
        "() => (typeof drag !== 'undefined' && drag) ? {mode: drag.mode, primary: drag.primary} : null"
    )
    page.mouse.move(vx + dx_px, vy + dy_px, steps=8)
    page.mouse.up()

    after = _pose(page, scan_i)
    expected_dx_m = dx_px / cam_s
    expected_dy_m = -dy_px / cam_s  # plan view: screen Y is inverted vs world Y
    got_dx_m = after["x"] - before["x"]
    got_dy_m = after["y"] - before["y"]
    assert abs(got_dx_m - expected_dx_m) < 0.02, (
        f"x moved {got_dx_m:.3f} m, expected {expected_dx_m:.3f} m from a {dx_px}px drag "
        f"at {cam_s:.1f} px/m (mousedown at ({vx:.1f},{vy:.1f}) started drag={diag!r})"
    )
    assert abs(got_dy_m - expected_dy_m) < 0.02, (
        f"y moved {got_dy_m:.3f} m, expected {expected_dy_m:.3f} m from a {dy_px}px drag at {cam_s:.1f} px/m"
    )
    print(f"    dragged {dx_px},{dy_px}px at {cam_s:.1f}px/m -> dx={got_dx_m:.3f}m dy={got_dy_m:.3f}m")


def test_navigate_never_moves_scan(page):
    """Navigate is the default tool and a drag in it never moves a scan, whatever is under the cursor: the pose is
    unchanged and the camera did move, so the drag was taken as a pan."""
    _goto(page)
    default_tool = page.evaluate("() => tool")
    assert default_tool == "navigate", f"default tool on load is {default_tool!r}, expected 'navigate'"

    scan_i = _select_scan_row(page, 0)
    before = _pose(page, scan_i)
    pt = _hit_testable_point(page, scan_i)
    assert pt, f"could not find any point of scan {scan_i} to drag directly over"
    rect = _canvas_rect(page)
    vx, vy = _to_viewport(rect, (pt["x"], pt["y"]))
    cam_before = page.evaluate("() => ({x: cam.x, y: cam.y})")

    page.mouse.move(vx, vy)
    page.mouse.down()
    page.mouse.move(vx + 60, vy + 40, steps=8)
    page.mouse.up()

    after = _pose(page, scan_i)
    cam_after = page.evaluate("() => ({x: cam.x, y: cam.y})")

    assert after["x"] == before["x"] and after["y"] == before["y"] and after["yaw"] == before["yaw"], (
        f"a drag starting directly over scan {scan_i}'s own points moved it while "
        f"in Navigate mode: before={before}, after={after}"
    )
    moved_cam = abs(cam_after["x"] - cam_before["x"]) + abs(cam_after["y"] - cam_before["y"])
    assert moved_cam > 1e-6, (
        f"the camera did not move either ({cam_before} -> {cam_after}) - the drag looks "
        f"dropped entirely rather than consumed as a pan"
    )
    print(
        f"    scan pose exactly unchanged (x={before['x']:.4f} y={before['y']:.4f} "
        f"yaw={before['yaw']:.4f}), camera panned by {moved_cam:.3f} instead"
    )


def _cam_azi_ele(page):
    return page.evaluate("() => ({x: cam.x, y: cam.y, azi: azi, ele: ele})")


def test_left_drag_pans_outside_plan_view(page):
    """Left-drag in Navigate pans outside Plan too (whenever the elevation is not near the horizon): the camera
    translates and azi/ele stay exactly unchanged."""
    _goto(page)
    page.locator('[data-view="iso"]').click()
    before = _cam_azi_ele(page)

    rect = _canvas_rect(page)
    cx, cy = rect["x"] + 300, rect["y"] + 300
    page.mouse.move(cx, cy)
    page.mouse.down()
    page.mouse.move(cx + 50, cy - 30, steps=8)
    page.mouse.up()

    after = _cam_azi_ele(page)
    assert after["azi"] == before["azi"] and after["ele"] == before["ele"], (
        f"left-drag in Iso still rotated the view: {before} -> {after}"
    )
    moved = abs(after["x"] - before["x"]) + abs(after["y"] - before["y"])
    assert moved > 1e-6, f"left-drag in Iso did not pan either: {before} -> {after}"
    print(
        f"    Iso left-drag panned by {moved:.3f} (world units), azi/ele held at "
        f"{before['azi']:.1f}/{before['ele']:.1f}"
    )


def test_middle_and_right_drag_always_orbit(page):
    """Middle and right drag orbit in every view, Plan included."""
    _goto(page)
    rect = _canvas_rect(page)
    cx, cy = rect["x"] + 300, rect["y"] + 300
    for view in ("plan", "iso"):
        page.locator(f'[data-view="{view}"]').click()
        for button in ("middle", "right"):
            before = _cam_azi_ele(page)
            page.mouse.move(cx, cy)
            page.mouse.down(button=button)
            page.mouse.move(cx + 40, cy + 25, steps=8)
            page.mouse.up(button=button)
            after = _cam_azi_ele(page)
            assert after["x"] == before["x"] and after["y"] == before["y"], (
                f"{button}-drag in {view} panned the camera instead of orbiting: {before} -> {after}"
            )
            rotated = abs(after["azi"] - before["azi"]) + abs(after["ele"] - before["ele"])
            assert rotated > 1e-6, f"{button}-drag in {view} did not orbit either: {before} -> {after}"
    print("    middle- and right-drag orbit (never pan) confirmed in both Plan and Iso")


def test_side_view_is_exactly_level_and_left_drag_pans_it(page):
    """Side is exactly level, and left-drag slides the picture with the mouse, sideways and up/down."""
    _goto(page)
    page.locator('[data-view="side"]').click()
    assert page.evaluate("() => ele") == 0, "Side view is not exactly level"
    probe = "() => proj(1.5, -2.0, 3.0)"  # any fixed world point; it must follow the mouse
    before = page.evaluate(probe)
    angles = page.evaluate("() => ({azi: azi, ele: ele})")

    rect = _canvas_rect(page)
    cx, cy = rect["x"] + 300, rect["y"] + 300
    page.mouse.move(cx, cy)
    page.mouse.down()
    page.mouse.move(cx + 50, cy + 30, steps=8)
    hint_shown = page.locator("#hint").is_visible()
    page.mouse.up()

    after = page.evaluate(probe)
    assert page.evaluate("() => ({azi: azi, ele: ele})") == angles, "left-drag orbited a level view instead of panning"
    assert abs((after[0] - before[0]) - 50) < 0.01 and abs((after[1] - before[1]) - 30) < 0.01, (
        f"the picture did not follow a 50,30 px drag: a fixed point moved {after[0] - before[0]:.3f},"
        f"{after[1] - before[1]:.3f} px"
    )
    assert not hint_shown, "an 'orbiting instead' style hint is still being shown in a level view"
    print(
        f"    Side is ele=0 exactly; a 50,30 px left-drag moved a fixed point by "
        f"{after[0] - before[0]:.2f},{after[1] - before[1]:.2f} px, no orbit, no hint"
    )


def test_shift_drag_height_unaffected_by_the_pan_orbit_swap(page):
    """Shift+drag still changes height in every view. Needs the Move tool: in Navigate a drag always pans or orbits."""
    _goto(page)
    page.locator('[data-view="iso"]').click()
    page.locator('[data-tool="move"]').click()
    scan_i = _select_scan_row(page, 0)
    before = _pose(page, scan_i)
    pt = _hit_testable_point(page, scan_i)
    assert pt, f"could not find any point of scan {scan_i} to drag directly over"
    rect = _canvas_rect(page)
    vx, vy = _to_viewport(rect, (pt["x"], pt["y"]))

    page.mouse.move(vx, vy)
    page.keyboard.down("Shift")
    page.mouse.down()
    page.mouse.move(vx, vy - 40, steps=8)
    page.mouse.up()
    page.keyboard.up("Shift")

    after = _pose(page, scan_i)
    assert after["dz"] != before["dz"], f"shift+drag in Iso did not change height: {before} -> {after}"
    assert after["x"] == before["x"] and after["y"] == before["y"], (
        f"shift+drag in Iso also moved x/y, expected height only: {before} -> {after}"
    )
    print(f"    shift+drag height in Iso: dz {before['dz']:.3f} -> {after['dz']:.3f}, x/y unchanged")


def test_every_way_into_side_view_is_exactly_level(page):
    """Toolbar, view cube faces and level-view edges, and numpad 2/4/6/8 all land at elevation 0 with the height
    offset cleared."""
    _goto(page)

    def dirty():  # start from a non-Side view with a stale height offset, so a reset is visible
        page.locator('[data-view="iso"]').click()
        page.evaluate("() => { cam.z = 1.5; }")

    def check(how):
        got = page.evaluate("() => ({view: view, ele: ele, z: cam.z})")
        assert got == {"view": "side", "ele": 0, "z": 0}, f"{how}: expected exactly level Side, got {got}"

    dirty()
    page.locator('[data-view="side"]').click()
    check("toolbar Side")
    for face in ("side0", "side90", "side180", "side-90"):
        dirty()
        page.locator(f'.vc-face[data-vc="{face}"]').dispatch_event("click")
        check(f"view cube face {face}")
    edges = page.locator('.vc-hot[title="level view"]')
    assert edges.count() == 4, f"expected 4 level-view edge hotspots on the view cube, found {edges.count()}"
    for i in range(4):
        dirty()
        edges.nth(i).dispatch_event("click")
        check(f"view cube level-view edge #{i}")
    for key in ("2", "4", "6", "8"):
        dirty()
        page.keyboard.press(f"Numpad{key}")
        check(f"Numpad{key}")
    print("    toolbar, 4 cube faces, 4 cube edges and numpad 2/4/6/8 all land on ele=0, cam.z=0")


def test_side_view_boxes_and_walls_draw_flat(page):
    """At every azimuth in Side view a box's top and bottom edges are exactly level on screen, and every detected wall
    is a real vertical rectangle that rises with the scan's height offset."""
    _goto(page)
    page.locator('[data-view="side"]').click()
    res = page.evaluate(r"""() => {
        const out = {boxSpread: 0, walls: 0, wallBad: [], minHeight: 1e9, dzShift: null};
        // A scan the user has tilted legitimately tilts its walls; level them for the check, put back after.
        const saved = S.map(q => [q.pitch, q.roll, q.dz]);
        for (const q of S) { q.pitch = 0; q.roll = 0; }
        for (const a of [0, 90, 180, 270]) {
            jumpView('side', a, 0);
            const ys = {0: [], 3: []};
            for (const x of [0, 6]) for (const y of [0, 9]) for (const z of [0, 3]) ys[z].push(proj(x, y, z)[1]);
            for (const z of [0, 3]) out.boxSpread = Math.max(out.boxSpread, Math.max(...ys[z]) - Math.min(...ys[z]));
            for (const s of S) {
                if (!s.walls || !s.walls.length || !s.xy || !s.xy.length) continue;
                for (const w of s.walls) {
                    const c = wallCorners(s, w).map(p => proj(p[0], p[1], p[2]));
                    out.walls++;
                    const [z0, z1] = wallHeightRange(s, w);
                    out.minHeight = Math.min(out.minHeight, z1 - z0);
                    const level = Math.abs(c[0][1] - c[1][1]) < 1e-6 && Math.abs(c[2][1] - c[3][1]) < 1e-6;
                    const upright = Math.abs(c[0][0] - c[3][0]) < 1e-6 && Math.abs(c[1][0] - c[2][0]) < 1e-6;
                    if (!level || !upright || !(c[2][1] < c[0][1])) out.wallBad.push(`${s.name} W${w.i} azi ${a}`);
                }
            }
        }
        const s = S.find(q => q.walls && q.walls.length && q.xy && q.xy.length);
        if (s) {
            const z0 = wallCorners(s, s.walls[0])[0][2];
            s.dz += 2;
            out.dzShift = wallCorners(s, s.walls[0])[0][2] - z0;
        }
        S.forEach((q, i) => { q.pitch = saved[i][0]; q.roll = saved[i][1]; q.dz = saved[i][2]; });
        return out;
    }""")
    assert res["boxSpread"] < 1e-6, f"a level box edge is not level on screen: spread {res['boxSpread']} px"
    assert res["walls"] > 0, "no detected walls found on any scan, so the wall check proved nothing"
    assert not res["wallBad"], f"walls that are not level, upright rectangles: {res['wallBad'][:5]}"
    assert res["minHeight"] > 0.3, f"a wall came out only {res['minHeight']:.2f} m tall: no vertical extent was found"
    assert res["dzShift"] is not None and abs(res["dzShift"] - 2) < 1e-6, (
        f"raising a scan 2 m moved its walls by {res['dzShift']}, so they are not following the points"
    )
    print(
        f"    {res['walls']} wall rectangles checked at 4 azimuths, all level and upright, shortest "
        f"{res['minHeight']:.2f} m; box edges level to {res['boxSpread']:.1e} px; walls follow height offset"
    )


def test_projection_is_orthographic(page):
    """No perspective: the same world step is the same screen step wherever it starts, in every view, and the shader's
    w is always 1."""
    _goto(page)
    worst = page.evaluate(r"""() => {
        let worst = 0;
        for (const [a, e] of [[0, 90], [35, 32], [200, 20], [90, 0], [-45, 60]]) {
            jumpView('iso', a, e);
            for (const d of [[1, 0, 0], [0, 1, 0], [0, 0, 1], [2, -3, 4]]) {
                let ref = null;
                for (const p of [[0, 0, 0], [7, -4, 2], [-30, 25, 9], [100, 80, -5]]) {
                    const p0 = proj(p[0], p[1], p[2]), p1 = proj(p[0] + d[0], p[1] + d[1], p[2] + d[2]);
                    const step = [p1[0] - p0[0], p1[1] - p0[1]];
                    if (!ref) ref = step;
                    worst = Math.max(worst, Math.abs(step[0] - ref[0]), Math.abs(step[1] - ref[1]));
                }
            }
        }
        return worst;
    }""")
    assert worst < 1e-6, (
        f"a world step gave different screen steps at different places (worst {worst} px): not orthographic"
    )
    ws = page.evaluate(r"""() => {
        const src = Array.from(document.scripts).map(s => s.textContent).join('\n');
        return Array.from(src.matchAll(/gl_Position\s*=\s*vec4\(([^;]*)\)\s*;/g)).map(m => m[1].replace(/\s+/g, ''));
    }""")
    assert len(ws) >= 2, f"could not find the vertex shader's gl_Position assignments: {ws}"
    assert all(w.endswith(",1.0") for w in ws), f"a gl_Position has a w other than 1.0 (a perspective divide): {ws}"
    hud = page.locator("#activeToolLabel").get_attribute("title")
    assert "orthographic" in hud, f"the status bar's hover text does not say the view is orthographic: {hud!r}"
    print(
        f"    linear in 5 views (worst error {worst:.1e} px), {len(ws)} shader gl_Position(s) all w=1.0, HUD says orthographic"
    )


def test_wheel_zoom_in_a_level_view_holds_the_point_under_the_cursor(page):
    """Wheel zoom in Side view keeps the world point under the cursor fixed sideways and in height, even after the view
    has been panned up."""
    _goto(page)
    page.locator('[data-view="side"]').click()
    page.evaluate("() => { cam.z = 2.0; draw(); }")
    rect = _canvas_rect(page)
    mx, my = 420, 260
    world = page.evaluate(
        "([mx, my]) => { const w = s2w(mx, my); return [w[0], w[1], cam.z + (cv.height/2 - my)/cam.s]; }", [mx, my]
    )
    s_before = page.evaluate("() => cam.s")
    page.mouse.move(rect["x"] + mx, rect["y"] + my)
    page.mouse.wheel(0, -120)
    page.mouse.wheel(0, -120)
    s_after = page.evaluate("() => cam.s")
    assert s_after > s_before, f"wheel did not zoom in ({s_before} -> {s_after})"
    got = page.evaluate("(p) => proj(p[0], p[1], p[2])", world)
    assert abs(got[0] - mx) < 0.01 and abs(got[1] - my) < 0.01, (
        f"the point under the cursor drifted to {got[0]:.2f},{got[1]:.2f} from {mx},{my} while zooming"
    )
    print(f"    zoom {s_before:.1f} -> {s_after:.1f} px/m held the point under the cursor within 0.01 px")


def test_a_burst_of_wheel_events_zooms_by_distance_and_draws_once(page):
    """A touchpad sends many small wheel events per frame. The zoom follows the distance scrolled, in pixels or lines,
    so it is the same however a browser batches them, small pixel steps (a touchpad's) count TOUCHPAD_GAIN times a
    wheel click's, and the view redraws once per frame, not once per event."""
    _goto(page)
    result = page.evaluate("""async () => {
        const r = cv.getBoundingClientRect(), x = r.left + 300, y = r.top + 200;
        const wheel = (dy, mode) => cv.dispatchEvent(new WheelEvent('wheel',
            {clientX: x, clientY: y, deltaY: dy, deltaMode: mode, bubbles: true, cancelable: true}));
        await new Promise(res => requestAnimationFrame(res));
        const realGL = glDrawPoints; let draws = 0;
        glDrawPoints = function () { draws++; return realGL.apply(this, arguments); };
        try {
            const s0 = cam.s;
            for (let i = 0; i < 20; i++) wheel(-5, 0);           // 20 x 5 px = one notch, in one frame
            const pixels = cam.s / s0, drawsNow = draws;
            const s2 = cam.s; wheel(-100, 0);                     // one mouse-wheel click
            const click = cam.s / s2;
            await new Promise(res => requestAnimationFrame(() => requestAnimationFrame(res)));
            const s1 = cam.s;
            for (let i = 0; i < 4; i++) wheel(1.5, 1);            // 4 x 1.5 lines = one notch out
            return {pixels, click, gain: TOUCHPAD_GAIN, lines: cam.s / s1, drawsNow, drawsAfterFrame: draws};
        } finally { glDrawPoints = realGL; }
    }""")
    want = 1.1 ** result["gain"]
    assert abs(result["pixels"] - want) < 1e-6, f"one notch of touchpad steps zoomed x{result['pixels']}, not x{want}"
    assert abs(result["click"] - 1.1) < 1e-6, f"a wheel click zoomed x{result['click']}, not x1.1"
    assert abs(result["lines"] - 1 / 1.1) < 1e-6, f"one notch of small line steps zoomed x{result['lines']}, not x1/1.1"
    assert result["drawsNow"] == 0, (
        f"{result['drawsNow']} redraws ran inside the burst instead of waiting for the frame"
    )
    assert result["drawsAfterFrame"] == 1, (
        f"21 wheel events in one frame drew {result['drawsAfterFrame']} times, not once"
    )
    print(
        f"    20 touchpad steps zoomed x{result['pixels']:.4f}, a wheel click x{result['click']:.4f}, "
        f"4 line steps x{result['lines']:.4f}, one redraw"
    )


def test_depth_cue_dims_far_points_in_the_angled_view_without_moving_anything(page):
    """View > Depth cue fades points farther from the viewer; it is display only, so no scan moves and turning it off
    restores the picture."""
    _goto(page)
    page.locator('[data-view="iso"]').click()
    brightness = """() => {
        draw();
        const off = document.createElement('canvas'); off.width = cvgl.width; off.height = cvgl.height;
        const o = off.getContext('2d'); o.drawImage(cvgl, 0, 0);
        const d = o.getImageData(0, 0, off.width, off.height).data;
        const [br, bg, bb] = themeCanvas.rgb.map(v => v * 255);
        let sum = 0;                                             // brightness of the points only, not of the background
        for (let i = 0; i < d.length; i += 4) sum += Math.max(0, d[i] - br) + Math.max(0, d[i + 1] - bg) + Math.max(0, d[i + 2] - bb);
        return sum;
    }"""
    assert not page.evaluate("() => $('cbDepthCue').checked"), "depth cue should start off"
    # With the glow on, overlapped points add up to white and hide the fade; the cue is judged with it off.
    glow_was_on = page.evaluate("() => { const on = $('cbAdd').checked; $('cbAdd').checked = false; return on; }")
    pose_before = _pose(page, 0)
    plain = page.evaluate(brightness)
    page.locator('.menubtn[data-menu="menuView"]').click()
    page.locator("#cbDepthCue").click(force=True)
    try:
        assert page.evaluate("() => $('cbDepthCue').checked"), "the switch did not turn on"
        cued = page.evaluate(brightness)
        assert plain > 100_000, f"no points drawn to judge (brightness {plain})"
        assert cued < plain * 0.95, f"depth cue changed nothing visible (point brightness {plain} -> {cued})"
        assert _pose(page, 0) == pose_before, "a display setting moved a scan"
    finally:
        if page.evaluate("() => $('cbDepthCue').checked"):
            page.locator("#cbDepthCue").click(force=True)
    assert abs(page.evaluate(brightness) - plain) <= plain * 0.01, "turning depth cue off did not restore the picture"
    page.evaluate("(on) => { $('cbAdd').checked = on; draw(); }", glow_was_on)
    print(
        f"    brightness {plain} -> {cued} with depth cue on ({(1 - cued / plain) * 100:.0f}% dimmer), back to normal when off"
    )


@pytest.mark.timeout(120)
def test_floors_and_ceilings_show_as_pieces_from_the_view_menu(page):
    """View > Floors and ceilings asks the server for the selected scan's pieces, draws each on its own plane with its
    height, lists them in the log, and a second ask is served from the cache."""
    _goto(page)
    page.wait_for_function("() => S.length && S[0].ready", timeout=60_000)
    page.evaluate("() => { selectScan(S[0].i, false, false); draw(); }")
    ink = """() => { draw(); const d = cx.getImageData(0, 0, cv.width, cv.height).data;
        let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i]) n++; return n; }"""
    page.locator('[data-view="plan"]').click()
    before = page.evaluate(ink)
    page.locator('.menubtn[data-menu="menuView"]').click()
    page.locator("#cbFloorsCeil").click(force=True)
    try:
        page.wait_for_function("() => S[0].fcState === 'ready' || S[0].fcState === 'error'", timeout=50_000)
        pieces = page.evaluate("() => S[0].fc")
        assert page.evaluate("() => S[0].fcState") == "ready", page.locator("#out").input_value()[-400:]
        assert pieces and all(
            p["label"] and p["outlines"] and p["kind"] in ("floor", "ceiling", "surface") for p in pieces
        ), pieces
        assert "floor and ceiling piece" in page.locator("#out").input_value()
        after = page.evaluate(ink)
        assert after > before + 500, f"no pieces drawn ({before} -> {after} inked pixels)"
        t0 = time.time()
        name = page.evaluate("() => S[0].name")
        again = call(f"{WORKSPACE_URL}/api/scans/{urllib.parse.quote(name)}/floors-ceilings", "GET", timeout=30)[
            "pieces"
        ]
        assert again == pieces and time.time() - t0 < 3, "the second ask was not the cached answer"
    finally:
        if page.evaluate("() => $('cbFloorsCeil').checked"):
            page.locator("#cbFloorsCeil").click(force=True)
    print(f"    {len(pieces)} pieces on {name}: " + "; ".join(p["label"] for p in pieces[:6]))
