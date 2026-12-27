"""Browser tests: The page itself: layout, menus, theme, console and the basics every load must get right."""

from __future__ import annotations

import contextlib
import os
import re

import pytest

from helpers import (
    SEEDED_LAST_RUN,
    WORKSPACE_URL,
    _canvas_rect,
    _clip_on,
    _goto,
    _menu_item,
    _open_settings,
    _pose,
    _scan_point_screen_pos,
    _select_scan_row,
    _show_bottom_tab,
    _to_viewport,
    call,
)


def test_escape_leaves_tool_and_shows_active_tool_label(page):
    """Escape leaves any tool (link and exclude included) and returns to Navigate; the active tool shows in its own
    always-visible label."""
    _goto(page)
    label = page.locator("#activeToolLabel")
    assert "Navigate" in label.inner_text(), f"label does not read Navigate by default: {label.inner_text()!r}"

    page.locator('[data-tool="exclude"]').click()
    assert page.evaluate("() => tool") == "exclude", "clicking Exclude region did not set the tool"
    assert "Exclude" in label.inner_text(), f"label did not update for the exclude tool: {label.inner_text()!r}"

    page.keyboard.press("Escape")
    page.wait_for_function("() => tool === 'navigate'", timeout=5000)
    assert "Navigate" in label.inner_text(), f"label did not return to Navigate after Escape: {label.inner_text()!r}"
    on_navigate = page.locator('[data-tool="navigate"]').evaluate("el => el.classList.contains('on')")
    assert on_navigate, "Navigate button is not highlighted after Escape"
    print("    active-tool label updates per tool; Escape from Exclude region returns to Navigate")


def test_run_cancel_and_save_are_on_the_top_bar_and_the_lists_are_bottom_tabs(page):
    """Run, Cancel and Save on the top bar, and the bottom tabs."""
    _goto(page)
    top = page.locator("#topbar")
    for sel in ("#bRunMenu", "#bCancelJob", "#bSave", "#bExportMenu"):
        assert top.locator(sel).count() == 1 and page.locator(sel).is_visible(), f"{sel} is not on the top bar"
    right = page.locator("#right")
    for gone in ("#bRunMenu", "#bSave", "#exclusionsList", "#removalsList", "#bClearLinks"):
        assert right.locator(gone).count() == 0, f"{gone} is still in the right panel"
    assert page.locator("#bottom #out").count() == 1, "the run messages are not on the Messages tab at the bottom"

    for button, marker, n in (("#bRunMenu", "runModal", 7), ("#bExportMenu", "exportModal", 4)):
        page.locator(button).click()
        window = page.locator(f'[data-menu-modal="{marker}"]')
        window.wait_for(state="visible")
        kinds = window.locator("[data-run-kind]")
        assert kinds.count() == n, f"{marker} lists {kinds.count()} kinds of run, expected {n}"
        for k in range(n):
            assert len(kinds.nth(k).inner_text().split("\n")) >= 2, "a kind of run has no description under its name"
        page.keyboard.press("Escape")
        window.wait_for(state="hidden")

    labels = page.locator("#bottomTabs [role='tab']").all_inner_texts()
    assert [l.split(" (")[0] for l in labels] == [
        "Links from runs",
        "Messages",
        "Anchors",
        "Exclusions",
        "Removed in review",
        "Landmarks",
        "Labels",
        "Measurements",
    ], labels
    assert not page.locator("#bClearLinks").is_visible(), "Clear all anchors shows outside its tab"
    _show_bottom_tab(page, "anchors")
    assert (
        page.locator("#bClearLinks").is_visible() and page.locator("#bClearLinks").inner_text() == "Clear all anchors"
    )
    _show_bottom_tab(page, "links")
    print(f"    top bar: Run..., Cancel, Save; Run window: 10 kinds with descriptions; tabs: {labels}")


def test_each_panel_folds_from_a_tab_on_the_view_that_covers_nothing(page):
    """Left, right and bottom panels each fold from a tab on the view's side of their divider."""
    _goto(page)
    overlap = """([a, b]) => {
        const r = document.querySelector(a).getBoundingClientRect(), s = document.querySelector(b).getBoundingClientRect();
        return r.left < s.right && s.left < r.right && r.top < s.bottom && s.top < r.bottom;
    }"""
    _clip_on(page)
    stage = page.locator("#stage").bounding_box()
    for tab, panel, dim, slider in (
        ("#leftCollapseTab", "#left", "width", "#rc-clip-y-root > div"),
        ("#rightCollapseTab", "#right", "width", "#rc-clip-z-root > div"),
        ("#bottomCollapseTab", "#bottom", "height", "#rc-clip-x-root > div"),
    ):
        box = page.locator(tab).bounding_box()
        assert stage["x"] <= box["x"] and box["x"] + box["width"] <= stage["x"] + stage["width"] + 0.5, (
            f"{tab} is not on the view"
        )
        assert not page.evaluate(overlap, [tab, slider]), f"{tab} covers its clip slider"
        before = page.locator(panel).bounding_box()[dim]
        page.locator(tab).click()
        folded = page.locator(panel).bounding_box()[dim]
        assert folded <= 1.5, f"{panel} is {folded} px after its tab was clicked (was {before})"
        assert page.locator(tab).is_visible(), f"{tab} vanished with its panel"
        page.locator(tab).click()
        back = page.locator(panel).bounding_box()[dim]
        assert abs(back - before) <= 2, f"{panel} came back at {back} px, was {before}"
        print(f"    {panel}: {before:.0f} px, folded to {folded:.0f}, back to {back:.0f}")
    assert not page.evaluate(overlap, ["#leftCollapseTab", "#scanlist"]), "the left tab covers the scan list"


def test_no_readout_or_notice_floats_over_the_view(page, project_file):
    """The placement line, tool hint, job notices and view readout are on the status bar, the seed summary in the
    Messages tab, and the bars with buttons docked above the view: inside the view only its own controls remain.
    Checked at a narrow and a wide viewport with the seed summary filled in."""
    project_file.edit(last_run=SEEDED_LAST_RUN)
    _goto(page)
    page.wait_for_function("() => getComputedStyle($('seedSummary')).display !== 'none'", timeout=5000)
    controls = [
        "cv",
        "cvgl",
        "rc-collapse-tabs",
        "bottomResize",
        "stageTop",
        "rc-ctxmenu",
        "viewcubeScene",
        "viewcubeAxes",
        "rc-scalebar-root",
        "rc-clip-x-root",
        "rc-clip-y-root",
        "rc-clip-z-root",
    ]
    for width, height in ((900, 700), (1920, 1080)):
        page.set_viewport_size({"width": width, "height": height})
        page.wait_for_timeout(100)
        r = page.evaluate(
            """(controls) => ({
            extra: [...$('stage').children].map(e => e.id).filter(id => !controls.includes(id)),
            onTop: [...$('stageTop').querySelectorAll('[id]')].map(e => e.id)
                .filter(id => id !== 'stageTopRow' && id !== 'stageTopRight' && !id.startsWith('rc-') && !$('displayPanel').contains($(id)) && id !== 'displayToggle'
                        && !$('rc-zoomslider-root').contains($(id))),
            where: ['stateLine', 'hint', 'jobNotice', 'staleWarn', 'activeToolLabel']
                .filter(id => !$(id).closest('[data-statusbar]')),
            seedInMessages: !!$('seedSummary').closest('#bottom'),
            noticesDocked: !!$('stageNotices').closest('#stageDock'),
        })""",
            controls,
        )
        assert not r["extra"], f"at {width}x{height}: something new floats on the view: {r['extra']}"
        assert not r["onTop"], f"at {width}x{height}: readouts along the top of the view: {r['onTop']}"
        assert not r["where"], f"at {width}x{height}: not on the status bar: {r['where']}"
        assert r["seedInMessages"] and r["noticesDocked"], f"at {width}x{height}: {r}"
    state = page.locator("#stateLine").inner_text()
    assert state and page.locator("#stateLine").is_visible(), f"the placement line is not showing: {state!r}"
    print(f"    placement line on the status bar: {state!r}; nothing but the view's own controls on the view")


OVERLAP_SIZES = ((1024, 768), (1280, 720), (1440, 900), (1920, 1080))


def _overlap_findings(page):
    """One line per problem the shared overlap detector finds on the page as it is now."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui_overlap_check.js"), encoding="utf-8") as fh:
        res = page.evaluate(fh.read())
    lines = [f"overlap: {o['a']} <-> {o['b']} ({o['w']}x{o['h']}px)" for o in res["overlaps"]]
    lines += [f"covered: {c['control']} under {c['coveredBy']}" for c in res["covered"]]
    lines += [f"clipped: {c['el']} ({c['why']}, {c['cut']}px)" for c in res["clipped"]]
    lines += [f"cut off: {c['el']} ({c['hidden']}% hidden by {c['by']})" for c in res["cutOff"]]
    return res["items"], lines


@pytest.mark.timeout(240)
def test_no_text_or_controls_overlap_at_common_window_sizes(page):
    """No text or controls on top of each other, in the states a person sees, at four window sizes: nothing drawn over
    anything else, no control covered, nothing cut off. Read only."""
    _goto(page)
    problems, checked = [], 0
    for width, height in OVERLAP_SIZES:
        page.set_viewport_size({"width": width, "height": height})
        page.wait_for_timeout(300)
        states = (
            ("default", lambda: None, lambda: None),
            (
                "status log full",
                lambda: page.evaluate(
                    "() => { setStatus('align done:'); for (let i = 0; i < 14; i++) appendStatus('  a scan vs another scan: "
                    "fitness=0.848 shift mean=1.295m max=1.864m discarded tilt=2.24deg [applied]'); }"
                ),
                lambda: page.evaluate("() => { $('out').style.display = 'none'; $('out').value = ''; }"),
            ),
            (
                "anchor tool",
                lambda: page.locator('[data-tool="anchor"]').click(),
                lambda: page.keyboard.press("Escape"),
            ),
            (
                "panels scrolled",
                lambda: page.evaluate(
                    "() => { for (const id of ['left', 'right', 'bottom']) { const e = document.getElementById(id); "
                    "e.scrollTop = id === 'bottom' ? 300 : e.scrollHeight; } }"
                ),
                lambda: page.evaluate(
                    "() => { for (const id of ['left', 'right', 'bottom']) document.getElementById(id).scrollTop = 0; }"
                ),
            ),
            (
                "menu Settings",
                lambda: page.get_by_role("button", name="Settings", exact=True).first.click(),
                lambda: page.keyboard.press("Escape"),
            ),
        )
        for name, setup, undo in states:
            setup()
            page.wait_for_timeout(250)
            items, lines = _overlap_findings(page)
            checked += 1
            assert items > 0, f"the detector saw no text at all at {width}x{height} [{name}]"
            problems += [f"{width}x{height} [{name}] {line}" for line in lines]
            undo()
            page.wait_for_timeout(150)
    assert not problems, "text or controls overlap or are cut off:\n  " + "\n  ".join(problems[:12])
    print(f"    {checked} size and state combinations checked, nothing overlapping, covered or cut off")


# 911x480 is 1366x720 at 150% browser zoom: zoom shrinks the window measured in CSS pixels by the same factor.
RESPONSIVE_SIZES = ((800, 600), (990, 700), (1280, 800), (1366, 720), (911, 480), (1920, 1080), (2560, 1440))

_LAYOUT_JS = """() => {
  const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; };
  const box = e => { const r = e.getBoundingClientRect(); return {x0: r.left, y0: r.top, x1: r.right, y1: r.bottom,
    name: e.id || e.getAttribute('data-tool') || e.getAttribute('data-view') || e.textContent.trim().slice(0, 20)}; };
  const hit = (a, b) => Math.min(a.x1, b.x1) - Math.max(a.x0, b.x0) > 1 && Math.min(a.y1, b.y1) - Math.max(a.y0, b.y0) > 1;
  const overlaps = list => { const out = [];
    for (let i = 0; i < list.length; i++) for (let j = i + 1; j < list.length; j++)
      if (hit(list[i], list[j])) out.push(list[i].name + ' / ' + list[j].name);
    return out; };
  const top = [...document.querySelectorAll('#topbar button, #topbarTitle')].filter(vis).map(box);
  const off = top.filter(b => b.x0 < -1 || b.y0 < -1 || b.x1 > innerWidth + 1 || b.y1 > innerHeight + 1).map(b => b.name);
  // A control in a strip that scrolls sideways (the bottom tabs) is reached by scrolling it.
  const scrolls = e => { for (let q = e.parentElement; q; q = q.parentElement) {
    const o = getComputedStyle(q).overflowX; if ((o === 'auto' || o === 'scroll') && q.scrollWidth > q.clientWidth) return true; }
    return false; };
  const appCtl = [...document.querySelectorAll('#app button, #app input, #app [role=slider], #app [role=separator]')]
    .filter(e => vis(e) && !scrolls(e)).map(box).filter(b => b.x0 < -1 || b.x1 > innerWidth + 1).map(b => b.name);
  const onView = ['#rc-clip-x-root > div', '#rc-clip-y-root > div', '#rc-clip-z-root > div', '#viewcubeScene',
    '#leftCollapseTab', '#rightCollapseTab', '#bottomCollapseTab', '#stageTopRight']
    .map(q => document.querySelector(q)).filter(e => e && vis(e)).map(e => ({...box(e), name: e.id || e.parentElement.id}));
  const size = id => { const e = document.getElementById(id); return vis(e) ? e.getBoundingClientRect() : {width: 0, height: 0}; };
  const st = size('stage'), rows = innerHeight - size('topbar').height - size('statusbar').height;
  return {topOverlaps: overlaps(top), topOff: off, appOff: appCtl, viewOverlaps: overlaps(onView),
    topH: size('topbar').height, stageW: st.width, stageH: st.height, rows,
    leftW: size('left').width, rightW: size('right').width, bottomH: size('bottom').height};
}"""


def test_the_workspace_fits_any_window_size(page):
    """From 800 px wide to 2560, and at 150% zoom: the top bar is at most two rows with no control on another or off
    screen, no control anywhere is off the side of the window, the view keeps at least half the width (less the
    gaps), is wider than either side panel and keeps half the height under the top bar, and the slice bars, view cube
    and panel tabs on the view never land on each other; the shared overlap detector finds nothing. A small window shuts panels for now without forgetting their
    sizes, and a shut panel's tab opens it. Read only."""
    _goto(page)
    before = page.viewport_size
    _clip_on(page)  # the slice bars take the most room
    problems, seen = [], []
    try:
        for width, height in RESPONSIVE_SIZES:
            page.set_viewport_size({"width": width, "height": height})
            page.wait_for_timeout(400)
            r = page.evaluate(_LAYOUT_JS)
            at = f"{width}x{height}"
            seen.append(
                f"{at}: top {r['topH']:.0f}, view {r['stageW']:.0f}x{r['stageH']:.0f}, "
                f"panels {r['leftW']:.0f}/{r['rightW']:.0f}/{r['bottomH']:.0f}"
            )
            if r["topH"] > 96:
                problems.append(f"{at}: the top bar is {r['topH']:.0f} px tall, more than two rows")
            problems += [f"{at}: top bar controls overlap: {o}" for o in r["topOverlaps"]]
            problems += [f"{at}: off screen: {o}" for o in r["topOff"] + r["appOff"]]
            problems += [f"{at}: on the view: {o}" for o in r["viewOverlaps"]]
            if r["stageW"] < 0.5 * width - 30 or r["stageW"] <= max(r["leftW"], r["rightW"]):
                problems.append(
                    f"{at}: the view is {r['stageW']:.0f} px wide, panels {r['leftW']:.0f}/{r['rightW']:.0f}"
                )
            if r["stageH"] < 0.5 * r["rows"] - 20:
                problems.append(f"{at}: the view is {r['stageH']:.0f} px tall of {r['rows']:.0f}")
            problems += [f"{at}: {line}" for line in _overlap_findings(page)[1]]
        # The smallest window shut the right panel for now: its tab opens it, and the saved state is untouched.
        page.set_viewport_size({"width": 800, "height": 600})
        with contextlib.suppress(Exception):  # the resize can land late; the check below reports it
            page.wait_for_function("() => autoShut.right", timeout=5000)
        if page.evaluate("() => autoShut.right"):
            page.locator("#rightCollapseTab").click()
            page.wait_for_timeout(200)
            opened = page.evaluate("() => [!panelShut('right'), localStorage.getItem(panelKey('right_shut'))]")
            assert opened[0], "the right panel's tab did not open it on a small window"
            assert opened[1] != "1", "opening a panel shut for now saved it as shut"
            page.evaluate("() => { keepSide = 'left'; applySidebarWidths(); }")  # the room back to the scan list
        else:
            problems.append("800x600: expected the right panel to be shut for now")
    finally:
        page.set_viewport_size(before)
        page.wait_for_timeout(300)
    assert not problems, "the layout does not fit:\n  " + "\n  ".join(problems[:20])
    print("    " + "\n    ".join(seen))


def test_console_clean(page):
    errors = _goto(page)
    # A /favicon.ico 404 is a browser network log, not the page's script; matched by the real response (_goto).
    generic_resource_errors = [e for e in errors if e.startswith("Failed to load resource")]
    real = [e for e in errors if not e.startswith("Failed to load resource")]
    if generic_resource_errors and not getattr(page, "expected_404", False):
        # A generic resource-load error happened but it wasn't one of the
        # two expected 404s - something else failed, which is real.
        real = real + generic_resource_errors
    assert not real, f"{len(real)} console error(s): {real}"


def test_scan_list_matches_api(page):
    _goto(page)
    api_scans = call(f"{WORKSPACE_URL}/api/scans", "GET", timeout=10)["scans"]
    rows = page.locator("#scanlist .scan")
    n_rows = rows.count()
    assert n_rows == len(api_scans), f"sidebar shows {n_rows} scan(s), /api/scans lists {len(api_scans)}"
    counts = page.evaluate("() => S.map(s => s.points)")
    assert len(counts) == n_rows
    zero = [c for c in counts if not c or c <= 0]
    assert not zero, f"{len(zero)} of {n_rows} scan(s) have a zero/missing point count"
    print(f"    {n_rows} scan(s), point counts: {counts}")


def test_webgl_renderer(page):
    _goto(page)
    text = page.locator("#statusbar").get_attribute("title")
    assert "WebGL" in text, f"the status bar's hover text does not report WebGL: {text!r}"


def test_build_info_matches_server(page):
    _goto(page)
    page_info = page.evaluate("() => window.BUILD_INFO")
    server_info = call(f"{WORKSPACE_URL}/api/version", "GET", timeout=10)
    assert page_info["build_time"] == server_info["build_time"], (
        f"page build_time {page_info['build_time']!r} != server build_time {server_info['build_time']!r}"
    )


def test_gpu_status_matches_reality(page):
    """The Settings GPU checkbox matches what /api/gpu-status reports, whichever way that goes, so the test passes with
    or without a GPU but fails on a disagreement."""
    _goto(page)
    status = call(f"{WORKSPACE_URL}/api/gpu-status", "GET", timeout=10)
    page.wait_for_function(
        "() => $('gpuStatusNote').textContent !== 'checking GPU status…'",
        timeout=10_000,
    )
    checked = page.locator("#cbGpu").is_checked()
    disabled = page.locator("#cbGpu").is_disabled()
    note_text = page.locator("#gpuStatusNote").inner_text()
    if status["gpu_usable"]:
        assert not disabled, f"card is usable ({status}) but the checkbox is disabled"
        assert str(status["cuda_device_count"]) in note_text, (
            f"usable GPU status not reflected in the note text: {note_text!r}"
        )
    else:
        assert disabled, f"card is not usable ({status}) but the checkbox is not disabled"
        assert not checked, "an unusable GPU must not be left checked"
    print(f"    gpu_usable={status['gpu_usable']}, checkbox disabled={disabled}, note: {note_text[:70]!r}")


def test_canvas_draws_something(page):
    _goto(page)
    # Composite both canvases (cvgl: WebGL points, cv: everything else) offscreen and count pixels that differ from
    # the dark background (#0b0e12), in one evaluate call so the WebGL buffer cannot clear in between.
    n_diff = page.evaluate(
        """() => {
            draw();
            const off = document.createElement('canvas');
            off.width = cv.width; off.height = cv.height;
            const octx = off.getContext('2d');
            octx.drawImage(cvgl, 0, 0);
            octx.drawImage(cv, 0, 0);
            const data = octx.getImageData(0, 0, off.width, off.height).data;
            let n = 0;
            for (let i = 0; i < data.length; i += 4) {
                if (Math.abs(data[i]-0x0b) > 6 || Math.abs(data[i+1]-0x0e) > 6
                    || Math.abs(data[i+2]-0x12) > 6) n++;
            }
            return n;
        }"""
    )
    assert n_diff > 500, f"only {n_diff} non-background pixel(s) drawn - looks blank"
    print(f"    {n_diff} non-background pixels")


def test_menu_bar_opens_and_closes(page):
    """Each top-bar menu (File, Edit, View, Settings, Help) opens its own panel with real content and closes on an
    outside click. Settings > Preferences and Help > Quick start open modals, found by their [data-menu-modal] marker."""
    _goto(page)
    popovers = ["menuFile", "menuEdit", "menuView", "menuMeasure", "menuRun", "menuSettings", "menuHelp"]
    for menu_id in popovers:
        page.locator(f'.menubtn[data-menu="{menu_id}"]').click()
        panel = page.locator(f"#{menu_id}")
        assert panel.is_visible(), f"{menu_id} did not open"
        text = panel.inner_text().strip()
        assert len(text) > 10, f"{menu_id} opened but looks empty: {text!r}"
        for other in popovers:
            if other != menu_id:
                assert not page.locator(f"#{other}").is_visible(), f"opening {menu_id} left {other} open too"
        # Click outside on the right sidebar's heading, which no menu panel covers.
        page.locator('h2:has-text("Selected")').click()
        assert not panel.is_visible(), f"{menu_id} did not close on an outside click"
    print(f"    all {len(popovers)} popover menu(s) open individually, show real content, and close")

    for menu_id, item, marker in (
        ("menuSettings", "mPreferences", "menuSettings"),
        ("menuHelp", "mHelpQuickStart", "menuHelp"),
    ):
        _menu_item(page, item)
        panel = page.locator(f'[data-menu-modal="{marker}"]')
        assert panel.is_visible(), f"{menu_id} modal did not open"
        text = panel.inner_text().strip()
        assert len(text) > 10, f"{menu_id} modal opened but looks empty: {text!r}"
        other_marker = "menuHelp" if marker == "menuSettings" else "menuSettings"
        assert not page.locator(f'[data-menu-modal="{other_marker}"]').is_visible(), (
            f"opening {menu_id} left the other modal open too"
        )
        # Close the modal with a click on its overlay at a fixed corner.
        page.mouse.click(5, 5)
        assert not panel.is_visible(), f"{menu_id} modal did not close on an outside click"
    print("    Settings and Help modals open individually, show real content, and close")


def test_help_shows_each_title_once_opens_centred_moves_resizes_and_scrolls_in_two_parts(page):
    """Help opens in the middle; each topic's title shows once; dragging the title bar moves it and the corner resizes
    it, remembered when it opens again; the topic list and the text scroll on their own; a double-click on the title
    bar puts it back."""
    _goto(page)
    page.evaluate("() => localStorage.removeItem('floatingPanel:modal:menuHelp')")
    box = "() => { const r = document.querySelector('[data-menu-modal=menuHelp]').closest('.mantine-Modal-content').getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; }"
    vw, vh = page.viewport_size["width"], page.viewport_size["height"]
    try:
        _menu_item(page, "mHelpQuickStart")
        x, y, w, h = page.evaluate(box)
        assert abs(x + w / 2 - vw / 2) <= 2 and abs(y + h / 2 - vh / 2) <= 2, f"Help is not centred: {x, y, w, h}"
        title = page.locator("[data-menu-modal=menuHelp] .help-title").inner_text().strip()
        same = page.locator("[data-menu-modal=menuHelp] .help-body h1", has_text=title).count()
        assert same == 1, f"the title {title!r} shows {same} times"
        head = page.locator(".movableModal .mantine-Modal-header").bounding_box()
        page.mouse.move(head["x"] + 200, head["y"] + 10)
        page.mouse.down()
        page.mouse.move(head["x"] + 120, head["y"] + 60, steps=5)
        page.mouse.up()
        x1, y1, _, _ = page.evaluate(box)
        assert abs(x1 - (x - 80)) <= 2 and abs(y1 - (y + 50)) <= 2, (
            f"dragging the title bar did not move it: {x, y} -> {x1, y1}"
        )
        page.mouse.move(x1 + w - 3, y1 + h - 3)
        page.mouse.down()
        page.mouse.move(x1 + w - 103, y1 + h - 83, steps=5)
        page.mouse.up()
        x1, y1, w1, h1 = page.evaluate(box)
        assert w1 < w - 80 and h1 < h - 60, f"dragging the corner did not resize it: {w, h} -> {w1, h1}"
        parts = page.evaluate("""() => [...document.querySelectorAll('[data-menu-modal=menuHelp] .help-nav, [data-menu-modal=menuHelp] .help-body')].map(e => {
            const r = e.getBoundingClientRect(), c = e.closest('.mantine-Modal-content').getBoundingClientRect();
            return r.bottom <= c.bottom + 1; })""")
        assert parts == [True, True], f"the list and the text do not fit the resized window: {parts}"
        page.keyboard.press("Escape")
        _menu_item(page, "mHelpQuickStart")
        x2, y2, w2, h2 = page.evaluate(box)
        assert max(abs(x2 - x1), abs(w2 - w1), abs(h2 - h1)) <= 3, "place and size were not remembered"
        page.locator(".movableModal .mantine-Modal-title").dblclick()
        x3, _, w3, _ = page.evaluate(box)
        assert abs(w3 - w) <= 2 and abs(x3 + w3 / 2 - vw / 2) <= 2, "a double-click did not put it back"
        page.keyboard.press("Escape")
    finally:
        page.evaluate("() => localStorage.removeItem('floatingPanel:modal:menuHelp')")
    print(f"    centred, title once ({title!r}), moved, resized, remembered, reset")


def test_help_text_is_large_and_section_names_stand_apart_from_their_pages(page):
    """In Help, section names and the open topic's title are bold and underlined, the pages under a section are not, and
    the text is at least 15px in the list and 16px in the topic, the shortcut list included."""
    _goto(page)
    _menu_item(page, "mHelpQuickStart")
    look = """(sel) => { const e = document.querySelector('[data-menu-modal=menuHelp] ' + sel), c = getComputedStyle(e);
        return { bold: +c.fontWeight >= 700, underlined: c.textDecorationLine === 'underline', size: parseFloat(c.fontSize) }; }"""
    section = page.evaluate(look, "[data-help-section] .mantine-NavLink-label")
    topic = page.evaluate(look, "[data-help-topic] .mantine-NavLink-label")
    title = page.evaluate(look, ".help-title")
    text = page.evaluate(look, ".help-body p")
    shortcuts = page.evaluate(look, "#hotkeyHelp")
    assert section["bold"] and section["underlined"], f"section names do not stand out: {section}"
    assert title["bold"] and title["underlined"], f"the topic's title does not stand out: {title}"
    assert not topic["bold"] and not topic["underlined"], f"pages look like section names: {topic}"
    assert min(section["size"], topic["size"]) >= 15, f"the topic list is too small: {section, topic}"
    assert min(text["size"], shortcuts["size"]) >= 16, f"the topic text is too small: {text, shortcuts}"
    page.keyboard.press("Escape")
    print(f"    sections {section['size']}px bold underlined, pages {topic['size']}px, text {text['size']}px")


def test_every_menu_item_the_page_binds_is_in_a_menu_and_shortcuts_are_real(page):
    """Every menu item id the page script binds is in the DOM, inside a top-bar menu. Each shortcut shown beside an item
    is one the page really has: letters come from its HOTKEYS table, and the Ctrl chords work. The items React drives
    itself (Measure, Run) do what they say."""
    _goto(page)
    script = page.evaluate("() => [...document.scripts].map(s => s.text).join('\\n')")
    bound = sorted(
        set(re.findall(r"\$\('(m[A-Z]\w*)'\)", script) + re.findall(r"batchMenuItem\('(m[A-Z]\w*)'", script))
    )
    assert len(bound) >= 15, f"found too few bound menu ids to trust the scan: {bound}"
    outside = page.evaluate(
        "(ids) => ids.filter(id => { const el = document.getElementById(id); return !el || !el.closest('[data-menu-panel]'); })",
        bound,
    )
    assert not outside, f"menu items the page script binds but no menu holds: {outside}"
    assert page.locator("#cbMouseAssist").count() == 0, "the unused mouse snapping switch is back"

    # Shortcuts are read from HOTKEYS when a menu opens, once the page is ready.
    page.locator('.menubtn[data-menu="menuView"]').click()
    letters = page.evaluate("""() => [...document.querySelectorAll('[data-menu-panel] [data-setting] [data-shortcut]')]
        .map(s => { const id = s.closest('[data-setting]').querySelector('input').id, k = s.textContent.trim().toLowerCase();
                    return [id, k, HOTKEYS[k] ? HOTKEYS[k].el : null]; })""")
    assert len(letters) >= 6, f"View menu shows too few letter shortcuts: {letters}"
    wrong = [row for row in letters if row[2] != "#" + row[0]]
    assert not wrong, f"a shown shortcut is not that control's HOTKEYS entry: {wrong}"
    chords = page.evaluate("""() => Object.fromEntries([...document.querySelectorAll('[data-menu-panel] button[id] [data-shortcut]')]
        .map(s => [s.closest('button').id, s.textContent.trim()]))""")
    assert chords == {"mUndo": "Ctrl+Z", "mRedo": "Ctrl+Shift+Z", "mSelectAll": "Ctrl+A", "mDeselect": "Ctrl+D"}, chords
    page.locator('h2:has-text("Selected")').click()
    page.keyboard.press("Control+a")
    assert page.evaluate("() => selection.size === S.filter(s => !s.deleted).length"), (
        "Ctrl+A did not select every scan"
    )
    page.keyboard.press("Control+d")
    assert page.evaluate("() => selection.size") == 1, "Ctrl+D did not collapse the selection"

    _menu_item(page, "mMeasureTool")
    assert page.evaluate("() => tool") == "measure", "Measure > Measure tool did not pick the Measure tool"
    page.locator('[data-tool="navigate"]').click()
    _show_bottom_tab(page, "links")
    _menu_item(page, "mMeasureList")
    assert page.locator("#bottomTabs-tab-measurements").get_attribute("aria-selected") == "true", (
        "Measure > Show measurements list did not bring the Measurements tab forward"
    )
    page.evaluate(
        "() => { window._settled = 0; window._realSettle = settleToMeasurements; settleToMeasurements = () => { window._settled++; }; }"
    )
    try:
        _menu_item(page, "mSettle")
        assert page.evaluate("() => window._settled") == 1, "Measure > Settle to measurements did not settle"
    finally:
        page.evaluate("() => { settleToMeasurements = window._realSettle; }")
    _menu_item(page, "mRun")
    assert page.locator('[data-menu-modal="runModal"]').is_visible(), "Run > Run... did not open the run window"
    page.keyboard.press("Escape")
    page.locator('.menubtn[data-menu="menuRun"]').click()
    assert page.locator("#mCancelRun").is_disabled(), "Run > Cancel run is live with nothing running"
    held = page.locator("#mHeldBack")
    assert "Review held-back moves" in held.inner_text() and held.locator("svg").count() == 1, (
        "the page's held-back label rewrite lost the item's icon or text"
    )
    print(f"    {len(bound)} bound menu ids all in a menu; {len(letters)} letter and {len(chords)} Ctrl shortcuts real")


@pytest.mark.isolated
@pytest.mark.timeout(120)
def test_context_menu_right_click(page):
    """Right-clicking empty space shows the view-level menu; right-clicking a scan in the 3D view selects it and shows the
    scan menu; its items (hide/show, lock/unlock, reset rotation, revert) have their documented effect."""
    _goto(page)
    page.locator('[data-view="plan"]').click()
    rect = _canvas_rect(page)

    def open_menu_on(scan_i):
        pt = _scan_point_screen_pos(page, scan_i)
        vx, vy = _to_viewport(rect, (pt["x"], pt["y"]))
        page.mouse.click(vx, vy, button="right")
        page.wait_for_function("() => !$('ctxMenu').hidden")

    def click_item(label):
        btn = page.locator("#ctxMenu button", has_text=label)
        assert btn.count() == 1, f"{label!r} item missing from the context menu"
        btn.click()
        page.wait_for_function("() => $('ctxMenu').hidden")

    # Empty space: found with the page's own hit() function rather than a
    # guessed pixel, so this does not depend on how 14 real scans happen to
    # be laid out on screen. Starts 20 px in: the view's rounded corner is not part of it.
    empty = page.evaluate(
        """() => {
            const r = cv.getBoundingClientRect();
            for (let x = 20; x < r.width; x += 20)
                for (let y = 20; y < r.height; y += 20)
                    if (hit(x, y) === null && document.elementFromPoint(r.x + x, r.y + y) === cv) return {x, y};
            return null;
        }"""
    )
    assert empty is not None, "could not find an empty spot on the canvas to right-click"
    page.mouse.click(rect["x"] + empty["x"], rect["y"] + empty["y"], button="right")
    page.wait_for_function("() => !$('ctxMenu').hidden")
    assert page.locator("#ctxMenu button").count() > 0, "empty-space context menu had no items"
    page.keyboard.press("Escape")
    page.wait_for_function("() => $('ctxMenu').hidden")

    # Right-click an unselected scan: it must be selected and get the menu. Every other scan is hidden first so hit()
    # cannot pick a closer point of theirs.
    target_i = _select_scan_row(page, 1)
    other_i = _select_scan_row(page, 0)
    assert other_i != target_i, "setup: need two distinct scans to prove the right-click re-selects"
    page.evaluate(
        "(i) => { S.forEach(s => { if (!s.deleted) s.vis = (s.i === i); }); glRebuildPoints(); }",
        target_i,
    )
    open_menu_on(target_i)
    sel_after = page.evaluate("() => sel")
    assert sel_after == target_i, f"right-clicking scan {target_i} did not select it (sel={sel_after})"

    click_item("Isolate")
    visible = page.evaluate("() => S.filter(s => !s.deleted && s.vis).map(s => s.i)")
    assert visible == [target_i], f"Isolate should leave only scan {target_i} visible, got {visible}"

    # Hide/Show (mBatchVis) and Lock/Unlock (mBatchLock), through the menu.
    was_vis = page.evaluate("(i) => S.find(s => s.i === i).vis", target_i)
    open_menu_on(target_i)
    click_item("Hide / Show")
    now_vis = page.evaluate("(i) => S.find(s => s.i === i).vis", target_i)
    assert now_vis != was_vis, "Hide / Show through the context menu did not toggle visibility"
    # Hide/Show just hid the scan, so show it again directly (setup, not under test) to right-click it below.
    page.evaluate(
        "(i) => { const s = S.find(x => x.i === i); s.vis = true; glRebuildPoints(); }",
        target_i,
    )

    was_locked = page.evaluate("(i) => S.find(s => s.i === i).lock", target_i)
    open_menu_on(target_i)
    click_item("Lock / Unlock")
    now_locked = page.evaluate("(i) => S.find(s => s.i === i).lock", target_i)
    assert now_locked != was_locked, "Lock / Unlock through the context menu did not toggle lock"
    if now_locked:
        # Undo the lock so the move/reset checks below are not refused by it.
        open_menu_on(target_i)
        click_item("Lock / Unlock")

    # Reset rotation: move and tilt the scan via setPose, then check the menu's Reset rotation zeros yaw/pitch/roll.
    page.evaluate(
        "(i) => { const s = S.find(x => x.i === i); setPose(s, {yaw: s.yaw + 0.3, x: s.x + 1.0}); }",
        target_i,
    )
    _pose(page, target_i)
    centre_before = page.evaluate(
        "(i) => { const s = S.find(x => x.i === i);"
        "  return worldCentre3(localCentre3(s), s.yaw, s.pitch, s.roll, s.x, s.y, s.dz); }",
        target_i,
    )
    open_menu_on(target_i)
    click_item("Reset rotation")
    after_reset = _pose(page, target_i)
    assert abs(after_reset["yaw"]) < 1e-9, f"Reset rotation through the menu left yaw={after_reset['yaw']}"
    # A scan turns about its own centre, so the centre is preserved, not the stored x/y.
    centre_after = page.evaluate(
        "(i) => { const s = S.find(x => x.i === i);"
        "  return worldCentre3(localCentre3(s), s.yaw, s.pitch, s.roll, s.x, s.y, s.dz); }",
        target_i,
    )
    drift = max(abs(a - b) for a, b in zip(centre_before, centre_after))
    assert drift < 1e-6, f"Reset rotation moved the scan's own centre by {drift:.6f}m - it should turn about it"

    # Simulate an alignment landing by writing the pose fields directly: setPose would re-stamp the hand placement.
    placed = _pose(page, target_i)
    page.evaluate(
        "(i) => { const s = S.find(x => x.i === i); s.humanX = s.x; s.humanY = s.y; "
        "s.humanYaw = s.yaw; s.humanDz = s.dz; s.humanPitch = s.pitch; s.humanRoll = s.roll; }",
        target_i,
    )
    page.evaluate(
        "(i) => { const s = S.find(x => x.i === i); s.yaw += 0.4; s.x += 2.0; }",
        target_i,
    )
    algo_moved = _pose(page, target_i)
    assert abs(algo_moved["x"] - placed["x"] - 2.0) < 1e-6, "setup: the simulated align move did not take"

    open_menu_on(target_i)
    click_item("Revert to my placement")
    after_revert = _pose(page, target_i)
    assert after_revert == placed, (
        f"Revert to my placement through the menu did not restore the pre-align pose: {after_revert} != {placed}"
    )
    print("    right-click menu: empty-space items, selects on click, Isolate/Hide/Lock/Reset/Revert all wired")


def _contrast_ratio(fg, bg):
    """WCAG contrast ratio between two [r, g, b] colours (1 = identical, 21 = black on white)."""

    def lum(c):
        r, g, b = [v / 255 for v in c[:3]]
        f = lambda v: v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
        return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)

    hi, lo = sorted((lum(fg), lum(bg)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


_TEXT_AND_BACKGROUND_JS = """(sel) => {
    const e = document.querySelector(sel); if (!e) return null;
    const rgb = s => (s.match(/[\\d.]+/g) || []).map(Number);
    let bg = null;
    for (let n = e; n; n = n.parentElement) {
        const c = rgb(getComputedStyle(n).backgroundColor);
        if (c.length >= 3 && (c.length < 4 || c[3] > 0.5)) { bg = c.slice(0, 3); break; }
    }
    return {fg: rgb(getComputedStyle(e).color).slice(0, 3), bg, disabled: !!e.disabled};
}"""


def test_a_theme_can_be_chosen_stays_readable_persists_and_dark_comes_back(page):
    """Settings > Appearance > Colours recolours the panels and menus, main text stays readable in every theme, the
    choice is remembered, and the viewport background follows the theme."""
    _goto(page)
    readable = (
        '.menubtn[data-menu="menuFile"]',
        "#scanlist .scan",
        "#scanlist .scan button",
        "#links button",
        "#themeSelect",
    )
    try:
        _open_settings(page, "Appearance")
        worst = (99.0, "")
        for name, canvas in (("light", "#0b0e12"), ("solarized", "#001f27"), ("synthwave", "#0e0720")):
            page.select_option("#themeSelect", name)
            assert page.evaluate("() => document.documentElement.dataset.theme") == name, f"{name} was not applied"
            assert page.evaluate("() => themeCanvas.hex") == canvas, (
                f"{name}: the viewport did not take the theme's canvas"
            )
            for sel in readable:
                got = page.evaluate(_TEXT_AND_BACKGROUND_JS, sel)
                if not got or not got["bg"] or got["disabled"]:  # a disabled control is meant to look faint
                    continue
                ratio = _contrast_ratio(got["fg"], got["bg"])
                worst = min(worst, (ratio, f"{name} {sel}"))
                assert ratio >= 4.5, (
                    f"{name}: {sel} text {got['fg']} on {got['bg']} is only {ratio:.1f}:1, hard to read"
                )
        page.select_option("#themeSelect", "light")
        _goto(page)
        assert page.evaluate("() => document.documentElement.dataset.theme") == "light", (
            "the theme did not survive a reload"
        )
        _open_settings(page, "Appearance")
        assert page.locator("#themeSelect").input_value() == "light", "the selector does not show the remembered theme"
        page.select_option("#themeSelect", "dark")
        assert page.evaluate("() => document.documentElement.dataset.theme") is None, (
            "dark should be the page's own colours"
        )
        assert page.evaluate("() => themeCanvas.hex") == "#0b0e12"
    finally:
        page.evaluate("() => applyTheme('dark')")
    print(
        f"    three themes readable (lowest contrast {worst[0]:.1f}:1 at {worst[1]}), remembered across a reload, dark restored"
    )


def test_an_idle_page_does_not_grow_its_memory(page):
    """Left alone, the page's live JavaScript memory stays level: the on-screen controls that follow page state each
    frame must not queue a React update per frame when nothing changed."""
    _goto(page)
    cdp = page.context.new_cdp_session(page)
    cdp.send("Performance.enable")

    def live_mb():
        cdp.send("HeapProfiler.collectGarbage")
        metrics = {m["name"]: m["value"] for m in cdp.send("Performance.getMetrics")["metrics"]}
        return metrics["JSHeapUsedSize"] / 1e6

    page.wait_for_timeout(3000)
    start = live_mb()
    page.wait_for_timeout(20000)
    grew = live_mb() - start
    assert grew < 0.8, f"the idle page's live memory grew {grew:.2f} MB in 20 s"
    print(f"    idle for 20 s: live memory changed {grew:+.2f} MB")
