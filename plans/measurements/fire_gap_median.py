#!/usr/bin/env python3
"""Median tool-call gap between message and fire."""

import argparse
import json
import os
import sys
from statistics import median

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from agentify.transcripts import iter_transcripts


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-dir", default=os.getcwd())
    parser.add_argument("--corpus", default=None)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    
    corpus = args.corpus or os.path.expanduser("~/.claude/projects")
    exclude = os.path.abspath(args.project_dir) if args.project_dir else None
    
    if not os.path.isdir(corpus):
        print(0)
        if args.record:
            _record(0, corpus)
        sys.exit(0)
    
    # Collect gaps between user messages and tool-call fires
    gaps = []
    current_session = None
    message_count = 0
    tool_count = 0
    
    for entry in iter_transcripts(corpus, exclude):
        sid = entry.get("session_id", "")
        
        # Reset counters on new session
        if sid != current_session:
            current_session = sid
            message_count = 0
            tool_count = 0
        
        role = entry.get("role", "")
        
        # Count user messages
        if role == "user":
            message_count += 1
        
        # Count tools
        elif role == "assistant":
            content = entry.get("content", "")
            if "tool_use" in str(content) or "tool_result" in str(content):
                tool_count += 1
                # Record gap if we have a message before this tool
                if message_count > 0:
                    gap = tool_count - message_count
                    if gap >= 0:
                        gaps.append(gap)
    
    if gaps:
        med = median(gaps)
        print(int(med))
        if args.record:
            _record(int(med), corpus)
    else:
        print(0)
        if args.record:
            _record(0, corpus)


def _record(value, corpus):
    path = os.path.join(os.path.dirname(__file__), "results.json")
    if not os.path.exists(path):
        data = {}
    else:
        with open(path) as f:
            try:
                data = json.load(f)
            except json.JSONDecodeError:
                data = {}
    
    data["fire_gap_median"] = {
        "value": value,
        "script": "fire_gap_median.py",
        "measured_at": "2026-07-14",
        "corpus": corpus,
    }
    
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


if __name__ == "__main__":
    main()
