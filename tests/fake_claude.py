#!/usr/bin/env python3
"""Deterministic stand-in for the `claude` binary, for offline engine tests.

Never talks to the network or burns real quota. Behavior is driven entirely
by environment variables so tests stay hermetic and repeatable:

- FAKE_CLAUDE_FIRE: comma-separated skill names. Emits one `tool_use` block
  per name (tool "Skill") in a single assistant message -- simulating
  several skills firing together in one turn (the collision matrix case).
- FAKE_CLAUDE_TOOL: a single non-Skill tool name to emit instead, to
  exercise "kill on first tool call regardless of which tool fired".
- FAKE_CLAUDE_POST_DELAY: seconds to sleep *after* emitting the tool-bearing
  line, before printing anything else. Used to prove the caller kills the
  process rather than waiting for it to finish.
- Neither set: emits a text-only assistant turn (no tool call) -- the
  negative / no-fire case.
- FAKE_CLAUDE_MARK_FILE: if set, touch this path on invocation, so a test
  can assert whether this script was invoked at all (e.g. dry-run must
  never invoke it).

`--output-format stream-json` selects probe mode (one JSON object per
line). Its absence selects plain generation mode: print
FAKE_CLAUDE_DESCRIPTION (or a deterministic default) as plain text and
exit -- used for the closed-loop's artifact-generation step.
"""
import json
import os
import sys
import time


def emit(obj: dict) -> None:
    print(json.dumps(obj), flush=True)


def main() -> None:
    args = sys.argv[1:]

    mark_file = os.environ.get("FAKE_CLAUDE_MARK_FILE", "")
    if mark_file:
        with open(mark_file, "a", encoding="utf-8") as f:
            f.write("invoked\n")

    prompt = ""
    if "-p" in args:
        idx = args.index("-p")
        if idx + 1 < len(args):
            prompt = args[idx + 1]

    stream_json = "--output-format" in args and "stream-json" in args

    if not stream_json:
        description = os.environ.get(
            "FAKE_CLAUDE_DESCRIPTION", f"Auto-generated helper for: {prompt[:60]}"
        )
        print(description)
        return

    fire = os.environ.get("FAKE_CLAUDE_FIRE", "")
    other_tool = os.environ.get("FAKE_CLAUDE_TOOL", "")
    post_delay = float(os.environ.get("FAKE_CLAUDE_POST_DELAY", "0") or "0")

    emit({"type": "system", "subtype": "init", "prompt": prompt})

    if fire:
        skills = [s.strip() for s in fire.split(",") if s.strip()]
        content = [
            {"type": "tool_use", "id": f"tu_{i}", "name": "Skill", "input": {"skill": s}}
            for i, s in enumerate(skills)
        ]
        emit({"type": "assistant", "message": {"role": "assistant", "content": content}})
    elif other_tool:
        emit(
            {
                "type": "assistant",
                "message": {
                    "role": "assistant",
                    "content": [
                        {"type": "tool_use", "id": "tu_0", "name": other_tool, "input": {}}
                    ],
                },
            }
        )
    else:
        emit(
            {
                "type": "assistant",
                "message": {
                    "role": "assistant",
                    "content": [{"type": "text", "text": "No skill needed here."}],
                },
            }
        )

    if post_delay:
        time.sleep(post_delay)

    emit({"type": "result", "subtype": "success"})


if __name__ == "__main__":
    main()
