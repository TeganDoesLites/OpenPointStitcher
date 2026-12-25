# Fixing and running again

Alignment is a loop, not a one-shot. After a run, check the result and fix what it got wrong, then run again from your corrected layout.

## The loop

1. **Run from my alignment.**
2. **Look** at the result: the notice at the top, the Links from runs tab, the messages, and the views. See [Reading the results](help:after-a-run).
3. **Fix** anything wrong by hand, using whichever of these fits:
   - Move or spin a scan that landed in the wrong place, and get it roughly right.
   - **Lock** the scans you trust, so the next run cannot move them.
   - Draw **anchors** between scans that share a clear feature. See [Anchors](help:anchors).
   - Name **landmarks** in review. See [Named landmarks](help:landmarks).
   - Clean up a scan that did not connect: take out what does not belong, mark its floor, then **Re-check its links** in its review panel.
   - Enter distances you **measured on site**. See [Measuring the venue](help:site-measurements).
   - **Revert** a scan the run moved wrongly to your placement.
4. **Run from my alignment** again. It starts from your fixes and only refines near them, and a scan whose best answer is where you put it simply stays there. If you drew anchors, pick **Run from my alignment, using my anchors too**.
5. Repeat until you are happy, then export.

## Limits that protect your layout

- No scan moves more than the **movement limits** allow; over the limit, it stays where you put it. Over the layout limit, the whole run is declined.
- A move that would make a good match worse is kept back for you to look at.
- With site measurements entered, a run ends by settling to them, so it cannot undo a layout that reads true.

These are all in [Aligning settings](help:settings-aligning).

## When a scan will not go where it belongs

See [Alignment problems](help:troubleshooting-alignment).
