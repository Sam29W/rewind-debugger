# Progress

M1-M6 complete (original).
Improvements complete:
1. Variables panel: shows ALL variables in scope at the current step, with changed values marked old → new.
2. Current line: highlighted at every step and scrolled into view.
3. Why panel: clicking "why?" beside a variable shows its cause tree; clicking a node jumps to that step and line.
4. Call stack: replaced call depth box with list of active functions and their arguments.
5. Controls: first, previous, play/pause, next and last buttons added.
6. Added examples/shared_list_bug.py (mutable default argument bug) with tests/test_m6_shared.py proving `why` explains it.

Tests: 31 passing. Demo regenerated at docs/demo.html.

- Repo URL: https://github.com/Sam29W/rewind-debugger.git
- Demo URL: file:///c/Users/ASUS TUF GAMING/projects/rewind/docs/demo.html
