# Settings: Saved versions

## Tidy saved versions automatically

Every save keeps a copy of the layout it replaced, so any earlier state can be brought back from **Restore a backup**. Over a long session that becomes hundreds of copies. With this on (the default), the older ones are thinned out whenever you save or open the project, by the two rules below.

Never removed, whatever the rules say: the newest copy, any copy you pinned in the restore list, and any copy a report or a run names. Removing is permanent. To see what a tidy would do first, use **Tidy up...** in the restore list. See [Saving, undo and saved versions](help:saving-and-backups).

## Keep every saved version from the last

Every copy newer than this is kept, however many there are, so the last stretch of work can always be stepped back through save by save. 1 hour (default), 3, 12 or 24 hours.

## Then keep one per hour for

Past that window, only the newest copy in each hour is kept, for this many days: 1 (default), 3 or 7. Older than that, only the newest copy in each day. A day you worked on the layout always keeps at least one copy.

## Keep a log of my hand moves

**On by default.** Each time you finish moving a scan by hand (a drag, the arrow keys, a typed number, a nudge button, or putting a scan back), one line is added to **hand-moves.jsonl** in the project's folder: which scan, where it was before and where you left it, how you moved it, which view you were in, and whether the place it started from was your own or a run's result. Undo and redo are recorded too, marked as such.

It stays on this computer. With Learn from my choices on, a move made within 30 minutes of a run that takes back at least half of what the run did to a scan counts as a small vote for where the scan was before the run. The file is plain text and capped in size (when full it is renamed hand-moves.old.jsonl and a new one starts). Tidying never touches it, and you can delete it whenever you like.

## Learn from my choices

**On by default.** Each time you answer in the held-back moves panel (A, B, a blend, or No difference), the tool notes what the two poses looked like to its built-in judge and your answer. From those answers it learns a small adjustment to the judge, held back so a few answers cannot swing it.

- It only uses the adjustment after 20 answers, and only if, tested on answers it was not trained on, it agrees with you clearly more often than the built-in judge did.
- Where site measurements touch the scan, the measurements win over your answer.
- The line under the switch says how many answers it has and how often it agrees with you, before and after.
- The adjustment is used by Run from my alignment to pick between candidate matches, and to order the held-back moves.

Everything stays on this computer: each project keeps its answers in **choices.jsonl** in its own folder, and a shared copy (so learning carries across projects) sits in the hidden **.openpointstitcher** folder beside your projects. This switch applies to every project.

**Forget what I taught it** deletes the shared answers, this project's answers and the learned adjustment, and the tool goes back to the built-in judge. Turning the switch off stops both learning and using what was learned.
