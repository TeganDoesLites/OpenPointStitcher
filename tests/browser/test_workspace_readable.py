"""Browser tests: every button and label can be read in all four colour sets, and the text size reaches every bar once."""

from __future__ import annotations

import pytest

from helpers import _goto, _menu_item, _select_scan_row

COLOUR_SETS = ("dark", "light", "solarized", "synthwave")

# Everything with text showing now: its size in screen pixels at the normal text size and its contrast against what is
# painted behind it. Greyed-out controls are meant to look faint, and the drawn view, its labels and the view cube are not text.
_FAINT_OR_SMALL_JS = """() => {
  const rgba = c => { const m = c.match(/[\\d.]+/g).map(Number);
    return c.startsWith('color(srgb') ? [m[0] * 255, m[1] * 255, m[2] * 255, m[3] ?? 1] : [m[0], m[1], m[2], m[3] ?? 1]; };
  const lin = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
  const lum = c => 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2]);
  const found = new Set(); let n = 0, buttons = 0;
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) {
    const text = walk.currentNode.textContent.trim(), e = walk.currentNode.parentElement;
    if (!/[\\p{L}\\p{N}]/u.test(text) || !e || ['SCRIPT', 'STYLE', 'OPTION', 'NOSCRIPT'].includes(e.tagName) || e.closest('svg')) continue;
    if (!e.checkVisibility({visibilityProperty: true, opacityProperty: true})) continue;
    if (e.closest(':disabled, [data-disabled], [aria-disabled=true]')) continue;
    const r = e.getBoundingClientRect(), top = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
    if (!r.width || !top || !(e.contains(top) || top.contains(e))) continue;   // scrolled away or under a window
    let layers = [], alpha = 1;
    for (let p = e; p; p = p.parentElement) {
      const c = getComputedStyle(p), b = rgba(c.backgroundColor);
      alpha *= +c.opacity;
      if (b[3] > 0) layers.push(b);
      if (b[3] >= 1) break;
    }
    let back = rgba(getComputedStyle(document.body).backgroundColor);
    for (const b of layers.reverse()) back = [0, 1, 2].map(i => back[i] * (1 - b[3]) + b[i] * b[3]);
    const s = getComputedStyle(e), f = rgba(s.color), a = f[3] * alpha;
    const fore = [0, 1, 2].map(i => back[i] * (1 - a) + f[i] * a), x = lum(fore), y = lum(back);
    const contrast = (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05), size = parseFloat(s.fontSize);
    n++; if (e.closest('button')) buttons++;
    if (contrast < 4.45) found.add(`"${text.slice(0, 40)}" is only ${contrast.toFixed(1)}:1`);
    if (size < 12) found.add(`"${text.slice(0, 40)}" is ${size} px, under 12`);
  }
  return {n, buttons, found: [...found]};
}"""


def _use_colours(page, name):
    page.evaluate("(t) => { localStorage.setItem('openpoint_theme', t); }", name)


@pytest.mark.timeout(240)
def test_every_button_and_label_can_be_read_in_all_four_colour_sets(page):
    """Dark, Light, Solarized and Synthwave: with the workspace, each menu, the Run and Export windows, Preferences and
    the three review steps open, all text is at least 12 px and stands out 4.5 to 1 from what is behind it."""
    _goto(page)
    before = page.evaluate("() => localStorage.getItem('openpoint_theme')")
    problems, pieces, buttons = [], 0, 0

    def look(where):
        nonlocal pieces, buttons
        page.wait_for_timeout(250)  # a window or a colour change fades in
        r = page.evaluate(_FAINT_OR_SMALL_JS)
        pieces, buttons = pieces + r["n"], buttons + r["buttons"]
        problems.extend(f"{where}: {f}" for f in r["found"])

    try:
        for name in COLOUR_SETS:
            _use_colours(page, name)
            _goto(page)
            _select_scan_row(page, 0)
            look(f"{name}, workspace")
            for button in page.locator(".menubtn[data-menu]").all():
                button.click()
                look(f"{name}, {button.inner_text()} menu")
                page.keyboard.press("Escape")
            for opener, window in (("#bRunMenu", "Run window"), ("#bExportMenu", "Export window")):
                page.locator(opener).click()
                look(f"{name}, {window}")
                page.keyboard.press("Escape")
                page.locator(".mantine-Modal-content").first.wait_for(state="hidden")
            _menu_item(page, "mPreferences")
            look(f"{name}, Preferences")
            page.keyboard.press("Escape")
            page.locator(".mantine-Modal-content").first.wait_for(state="hidden")
            _menu_item(page, "mReviewScan")
            for step in ("clean", "floor", "labels"):
                page.locator(f'#reviewBar [data-rvstep="{step}"]').click()
                look(f"{name}, review step {step}")
            page.locator("#rvDone").click()
    finally:
        page.evaluate(
            "(t) => t === null ? localStorage.removeItem('openpoint_theme') : localStorage.setItem('openpoint_theme', t)",
            before,
        )
    assert buttons > 200, f"only {buttons} button texts were looked at"
    assert not problems, f"{len(problems)} hard to read:\n  " + "\n  ".join(problems[:20])
    print(f"    {pieces} pieces of text, {buttons} of them on buttons, readable in {len(COLOUR_SETS)} colour sets")


def test_the_text_size_grows_every_bar_once_and_menus_stay_on_screen(page):
    """Settings > Appearance > Text size at its largest makes the menus, both side panels, the bottom tabs and the status
    bar grow by the same amount, leaves the view alone, and every menu still opens fully on screen."""
    parts = {
        "menu names": '.menubtn[data-menu="menuFile"]',
        "scan names": "#scanlist .scan",
        "Selected panel": "#bResetRot",
        "bottom tabs": "#bottomTabs-tab-messages",
        "status bar": "#stateLine",
    }
    # How much bigger text looks on screen: its own size times every zoom around it.
    look = """(parts) => Object.fromEntries(Object.entries(parts).map(([k, sel]) => { const e = document.querySelector(sel);
      let z = 1; for (let p = e; p; p = p.parentElement) z *= +getComputedStyle(p).zoom || 1;
      return [k, parseFloat(getComputedStyle(e).fontSize) * z]; }))"""
    _goto(page)
    _select_scan_row(page, 0)
    size = page.viewport_size
    before = page.evaluate("() => localStorage.getItem('openpoint_text_size')")
    try:
        page.set_viewport_size({"width": 1590, "height": 900})
        page.evaluate("() => { applyTextSize(1); applySidebarWidths(); }")
        normal = page.evaluate(look, parts)
        page.evaluate("() => { applyTextSize(3); applySidebarWidths(); }")
        largest = page.evaluate(look, parts)
        grew = {k: round(largest[k] / normal[k], 3) for k in parts}
        want = page.evaluate("() => +getComputedStyle(document.documentElement).getPropertyValue('--ui-zoom')")
        assert want > 1.2 and all(abs(g - want) < 0.01 for g in grew.values()), f"wanted {want} times: {grew}"
        assert page.evaluate("() => +getComputedStyle($('stage')).zoom || 1") == 1, "the view itself was zoomed"
        for button in page.locator(".menubtn[data-menu]").all():
            name = button.inner_text()
            button.click()
            box = page.locator(f"#{button.get_attribute('data-menu')}").bounding_box()
            assert box["x"] >= 0 and box["y"] >= 0, f"the {name} menu opens off screen: {box}"
            assert box["x"] + box["width"] <= 1590 and box["y"] + box["height"] <= 900, f"{name} runs off: {box}"
            page.keyboard.press("Escape")
    finally:
        page.set_viewport_size(size)
        page.evaluate(
            "(t) => t === null ? localStorage.removeItem('openpoint_text_size') : localStorage.setItem('openpoint_text_size', t)",
            before,
        )
    print(f"    every bar grew {want} times; every menu fits on a 1590x900 screen")
