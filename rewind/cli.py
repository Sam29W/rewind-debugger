"""Command-line interface for Rewind.

Commands:
    record SCRIPT -o OUT    record a script's execution to a trace file
    history TRACE NAME      print the change history of a variable
    why TRACE NAME [--step N] explain why a variable has its value
    html TRACE -o OUT       produce an offline HTML replay page
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import List, Optional

from . import recorder, trace, why, html as html_mod


def _load(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _fmt(value: object) -> str:
    if isinstance(value, dict):
        if value.get("type") in ("list", "tuple", "set", "dict"):
            return value.get("type", "value")
        return value.get("type", str(value))
    return json.dumps(value)


def cmd_record(args: argparse.Namespace) -> int:
    rec = recorder.Recorder()
    trace_dict = rec.record(args.script)
    out = args.output or "out/trace.json"
    import os

    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(trace_dict, fh, indent=2)
    print(f"wrote {out} ({len(trace_dict['steps'])} steps)")
    if trace_dict["error"]:
        print(f"script error: {trace_dict['error']['type']}: {trace_dict['error']['message']}")
    if trace_dict["truncated"]:
        print("trace truncated at 10,000 steps")
    return 0


def cmd_history(args: argparse.Namespace) -> int:
    tr = _load(args.trace)
    hist = trace.variable_history(tr, args.name)
    if not hist:
        print(f"no changes to {args.name!r}")
        return 0
    print(f"history of {args.name!r}:")
    for h in hist:
        print(f"  step {h['step']} line {h['line']} ({h['func']}):")
        print(f"    old: {_fmt(h['old'])}")
        print(f"    new: {_fmt(h['new'])}")
    return 0


def cmd_why(args: argparse.Namespace) -> int:
    tr = _load(args.trace)
    step = args.step
    if step is None:
        steps = tr.get("steps", [])
        step = steps[-1]["i"] if steps else 0
    out = why.explain(tr, args.name, step)
    print(out)
    return 0


def cmd_html(args: argparse.Namespace) -> int:
    tr = _load(args.trace)
    out = args.output or "out/replay.html"
    import os

    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    html_mod.build(tr, out)
    print(f"wrote {out}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rewind", description="Time-travel debugger for Python")
    sub = parser.add_subparsers(dest="command", required=True)

    p_record = sub.add_parser("record", help="record a script's execution")
    p_record.add_argument("script", help="script to run")
    p_record.add_argument("-o", "--output", default="out/trace.json")
    p_record.set_defaults(func=cmd_record)

    p_history = sub.add_parser("history", help="show a variable's change history")
    p_history.add_argument("trace", help="trace file")
    p_history.add_argument("name", help="variable name")
    p_history.set_defaults(func=cmd_history)

    p_why = sub.add_parser("why", help="explain why a variable has its value")
    p_why.add_argument("trace", help="trace file")
    p_why.add_argument("name", help="variable name")
    p_why.add_argument("--step", type=int, default=None, help="step to explain at")
    p_why.set_defaults(func=cmd_why)

    p_html = sub.add_parser("html", help="build an offline HTML replay page")
    p_html.add_argument("trace", help="trace file")
    p_html.add_argument("-o", "--output", default="out/replay.html")
    p_html.set_defaults(func=cmd_html)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
