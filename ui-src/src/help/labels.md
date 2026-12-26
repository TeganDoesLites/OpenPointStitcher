# Labelling points

Labels say what points really are: wall, half wall, door, window, furniture, floor, a person or a pet, and so on. They change nothing about alignment or export. They are the answer key the tool's wall, door, window and furniture finding is scored against, and what its point classifier learns from.

You never need to label anything to use the tool.

## Labelling

1. Open the scan in review. See [Reviewing and cleaning up a scan](help:review-scan).
2. Press **label points...** to open the labelling tools (they fold away so the bar stays small; **close labelling** folds them again).
3. **slice off the ceiling** slices the scan just under its ceiling and just above its floor, so you look down at the room from above.
4. Select points with Box, Lasso or Brush.
5. Pick what they are in **label as**, then press **label selected**.

**show labels** colours labelled points by their label.

The kinds come in three groups:

- **The building:** wall; half wall; hanging wall, beam or duct; floor; ceiling; door; doorway (the opening); window; curtain or blind.
- **Usually stays put:** cabinet; counter top; sink; tub or shower; toilet; fridge or freezer; oven or stove; dishwasher; washer or dryer; bed; bookshelf.
- **Can move between scans:** sofa; table or desk; chair or stool; other furniture; clutter (bags, boxes, odds and ends); person; pet or other animal.

The groups are only there to help you choose. The ones that stay put are the most useful to label. To line up two scans on something that stays put, such as a fridge, give it the same name in both as a landmark: see [Named landmarks](help:landmarks).

A kind needs a fair number of labelled points before the tool learns it by itself. Until then a fridge, a bed, a chair or clutter is learned as plain furniture, so nothing you label is wasted.

## The Labels tab

The **Labels** tab at the bottom lists every label with its scan and how many points it covers. **drop** takes one off; Undo puts it back.

Some rows may say **suggested**, with how sure the tool is. Those were suggested by the tool, not drawn by you. **keep** makes one an ordinary label that training then uses; **drop** throws it away.
