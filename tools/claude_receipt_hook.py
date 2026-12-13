"""PreToolUse hook: ask the candidate before any browser action that submits, sends or applies.

Reads the hook JSON on stdin. For Claude in Chrome clicks, key presses and batches, it looks
at the action summary, the pressed keys and the typed text. A match returns
permissionDecision "ask", so the click waits for the candidate's approval instead of running.
Anything else passes through unchanged. Never blocks reading tools.
"""
import json
import re
import sys

WORDS = re.compile(r"\b(submit|send|sends|confirm|finish|e-?sign|sign and|"
                   r"accept|agree|i agree|place order|pay|post|publish)\b", re.I)
KEYS = re.compile(r"\b(enter|return|kp_enter)\b", re.I)


def risky(item):
    if not isinstance(item, dict):
        return ""
    action = str(item.get("action", ""))
    summary = str(item.get("action_summary", ""))
    if action in ("left_click", "double_click", "triple_click", "right_click", "key", "type") \
            and WORDS.search(summary):
        return f"browser action looks like submit/send/consent: {summary!r}"
    if action == "key" and KEYS.search(str(item.get("text", ""))):
        return f"Enter key press ({summary!r})"
    return ""


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from receipt_gate import submit_block
    blocked = submit_block(data)
    if blocked:
        json.dump({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": blocked,
        }}, sys.stdout)
        return 0
    tool = data.get("tool_name", "")
    inp = data.get("tool_input", {}) or {}
    reason = ""
    if tool.endswith("__browser_batch"):
        for act in inp.get("actions", []) or []:
            if str(act.get("name", "")).endswith("computer") or act.get("name") == "form_input":
                reason = risky(act.get("input", {}))
                if reason:
                    break
    elif tool.endswith("__computer"):
        reason = risky(inp)
    elif tool.endswith("__form_input") and WORDS.search(str(inp.get("action_summary", ""))):
        reason = f"form input looks like consent: {inp.get('action_summary')!r}"
    if not reason and tool.endswith("__computer") and re.search(
            r"\b(?:resubmit|re-?apply|send application)\b", str(inp.get("action_summary", "")), re.I):
        reason = "application action"
    if reason:
        json.dump({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": "Guard: " + reason + ". the candidate presses Submit/Send/consent himself.",
        }}, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
