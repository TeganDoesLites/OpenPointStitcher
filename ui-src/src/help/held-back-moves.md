# Reviewing held-back moves

With **Keep back a move that makes a good match worse** on (Settings, Aligning, on by default), a run leaves a scan where it was when moving it would have made a good match with a neighbour worse, and lists the move it wanted. This is what stops one scan lining up with another at the cost of a third.

When the run ends with moves kept back, the panel opens on its own. Open it again later with **Review held-back moves** in the Run menu.

## The panel

- **A** is where the scan stayed. **B** is where the run wanted it.
- The **slider** puts the scan anywhere in between. **50/50** puts it halfway.
- **Best blend** finds the point in between that fits the neighbours best, trusting thin, crisp surfaces more than thick, fuzzy ones.
- **Flip A/B every second** switches back and forth so you can see the difference.
- Under it, each neighbour's fit at the pose shown: how much of the overlap is within 5 cm, and the middle gap. Green is better than at A, red is worse.
- Drag the panel's title to move it out of the way.

## Answering

- **Accept this** moves the scan to the pose shown, as one step Undo takes back.
- **Keep A** leaves it where it is.
- **No difference** says neither looks better and leaves it at A.
- **◀** and **▶** step between held-back moves; **Close** shuts the panel.

## When no blend can fix it

If both neighbours' surfaces are crisp and they still disagree, one scan may be bent. The panel says so and offers **Review and clean up** for that scan instead.

## It can learn from you

With **Learn from my choices** on (Settings, Saved versions, on by default), every answer here is remembered on this computer, and the move the tool is least sure about is shown first. See [Saved versions settings](help:settings-saved-versions).
