# While a run works

A run can take a while on a full venue. While it works:

- The **status bar** shows what it is doing and how long it has been going. Click it to see the job's messages.
- The **Progress** window shows each step as it reports, with a bar and **Cancel run**. It opens in the middle of the window. Drag its title bar to move it and its bottom-right corner to resize it; the tool remembers both, keeps it on screen when the browser gets smaller, and **↺** (or a double-click on the title) puts it back. A message too long for the window stays on one line: scroll sideways to read the rest, or make the window wider. **Hide** puts it away; the job keeps running. The same lines go to the **Messages** tab at the bottom.
- **Scans cannot be moved.** The run's result replaces every position when it lands, so an edit made meanwhile would be lost.
- The Resources settings are greyed out.
- The status bar shows **GPU busy** while a job that uses the graphics card runs.

## Cancel

**Cancel run** (top right) stops the running job at once, whatever it is doing. If it is already saving its results it finishes that first, about a second. Nothing from a stopped run is kept, and your placement is not changed. The view says **Cancelling...**, then **Cancelled** and the step it stopped in.

## A run that seems stuck

A run can hang in one step and keep the graphics card busy without moving on. After a long while with no progress (10 minutes unless changed), the status bar turns amber and starts with **Stuck?**, and the job's message says which step it is stuck in, or that its process has stopped answering. It clears as soon as the run moves again. Press **Cancel run** to stop it; that also frees the graphics card.

## When the graphics card is full

If another program is using most of the graphics card, a run matches its pairs on the processor instead, goes back to the card once it frees up, and says in its messages how many pairs moved. It still finishes, more slowly.

## Opening another project

If you open another project while a run is working, you are asked first: **Keep waiting** or **Stop it and open**. Stopping keeps the pairs already finished in the run report and does not change the placement.

When it finishes, see [Reading the results](help:after-a-run).
