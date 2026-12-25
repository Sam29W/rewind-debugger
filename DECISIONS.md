---
name: trace-attribution-rule
description: sys.settrace fires line events before the line runs, so a variable change observed at an event was caused by the previous line in that frame; changes are attributed to that line via one-event lookahead per frame.
metadata:
  type: decision
---

sys.settrace fires "line" before the line runs. Therefore a change observed when
processing an event was produced by the previous line executed in that same frame.
I attribute changes to that causing line by keeping, per frame, the previous event's
locals and filling the previous step's `changes` when the next event for that frame
arrives (diff of current vs previous locals). The final step of each frame gets empty
changes since nothing runs after it. Step ordering is preserved by appending a
placeholder at event-arrival time and back-filling `changes` later. This includes the
"return" event, where the diff against the previous line's locals attributes the final
line's effect to that line.
