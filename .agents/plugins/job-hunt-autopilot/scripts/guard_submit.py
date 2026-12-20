"""Antigravity PreToolUse hook: ask the candidate before any submit, consent, e-sign, or outbound email.

Reads Antigravity's camelCase PreToolUse JSON on stdin:
    {"toolCall": {"id": "...", "name": "...", "args": {...}}, ...}

Returns {"decision": "force_ask", "reason": "..."} when human confirmation is required,
or {} when the tool call may proceed normally. Never blocks discovery, reading, or PDF builds.
"""
import json
import re
import sys

RISKY_WORDS = re.compile(
    r"\b(submit|resubmit|re-?apply|send application|send|sends|confirm|finish|e-?sign|sign and|"
    r"accept|agree|i agree|consent|place order|pay|post|publish)\b",
    re.I,
)
SAFE_NEGATION = re.compile(
    r"\b(do not|don't|never|without|stop before|stopped before|pause before|not)\s+"
    r"(?:click\s+|press\s+|tick\s+)?"
    r"(?:submit|submitting|resubmit|re-?apply|send|sending|agree|consent|confirm|e-?sign|pay|publish)\b",
    re.I,
)
ENTER_KEYS = re.compile(r"\b(enter|return|kp_enter)\b", re.I)
MAIL_SEND_TOOLS = re.compile(r"(?:^|__)(send_message|reply|forward|send_email|send_mail)$", re.I)
PRIVATE_FILES = re.compile(
    r"\b(CLAUDE\.md|form_facts\.json|resume_content\.json|tracker_index\.csv|portal_vault\.json)\b",
    re.I,
)


def _has_unnegated_risk(text: str) -> str:
    if not text:
        return ""
    cleaned = SAFE_NEGATION.sub(" ", text)
    m = RISKY_WORDS.search(cleaned)
    return m.group(0) if m else ""


def _check_mcp_browser(inp: dict) -> str:
    if not isinstance(inp, dict):
        return ""
    action = str(inp.get("action", ""))
    summary = str(inp.get("action_summary", "") or inp.get("summary", ""))
    if action in ("left_click", "double_click", "triple_click", "right_click", "key", "type"):
        hit = _has_unnegated_risk(summary)
        if hit:
            return f"browser action looks like {hit!r}: {summary!r}"
    if action == "key" and ENTER_KEYS.search(str(inp.get("text", "") or inp.get("key", ""))):
        return f"Enter key press ({summary!r})"
    return ""


def evaluate(payload: dict) -> dict:
    """Evaluate a PreToolUse payload and return the Antigravity hook decision."""
    tool_call = payload.get("toolCall") or {}
    tool_name = str(tool_call.get("name") or payload.get("tool_name") or "")
    args = tool_call.get("args") or payload.get("tool_input") or {}
    if not isinstance(args, dict):
        args = {}

    reason = ""

    # 1. Mail / messaging MCP send tools (distinct from Antigravity's agent send_message)
    if tool_name.startswith("mcp__") and MAIL_SEND_TOOLS.search(tool_name):
        reason = f"outbound message tool {tool_name!r} requires candidate confirmation"

    # 2. Browser MCP actions (if any browser MCP is attached)
    elif tool_name.startswith("mcp__") and (
        tool_name.endswith("__browser_batch") or "browser" in tool_name.lower()
    ):
        for act in args.get("actions", []) or []:
            if isinstance(act, dict):
                reason = _check_mcp_browser(act.get("input", {}) or act)
                if reason:
                    break
        if not reason:
            reason = _check_mcp_browser(args)

    # 2b. Antigravity call_mcp_tool calls (e.g. chrome-devtools or mail MCP)
    elif tool_name == "call_mcp_tool":
        server = str(args.get("ServerName", "")).lower()
        mcp_tool = str(args.get("ToolName", ""))
        mcp_args = args.get("Arguments")
        if not isinstance(mcp_args, dict):
            mcp_args = {}
        if MAIL_SEND_TOOLS.search(mcp_tool):
            reason = f"outbound message tool {mcp_tool!r} on {server or 'mcp'!r} requires candidate confirmation"
        elif "chrome" in server or "browser" in server:
            if mcp_tool == "press_key" and ENTER_KEYS.search(str(mcp_args.get("key", ""))):
                reason = f"Enter key press via {server}"
            else:
                reason = _check_mcp_browser(mcp_args)

    # 3. Antigravity built-in browser subagent / follow-up messages
    elif tool_name in ("invoke_subagent", "send_message"):
        type_name = str(args.get("TypeName", "")).lower()
        role = str(args.get("Role", "")).lower()
        text = str(args.get("Prompt", "") or args.get("Message", ""))
        if type_name == "browser" or "browser" in role or "form" in role or "portal" in role:
            hit = _has_unnegated_risk(text)
            if hit:
                reason = f"browser task mentions {hit!r}; candidate controls Submit, consents, and e-signatures"

    # 4. Shell commands: guard against pushing private candidate data
    elif tool_name == "run_command":
        cmd = str(args.get("CommandLine", ""))
        if re.search(r"\bgit\s+push\b", cmd, re.I) and PRIVATE_FILES.search(cmd):
            reason = "command references private candidate files alongside git push"

    if reason:
        return {
            "decision": "force_ask",
            "reason": f"Guard: {reason}. Candidate reviews and confirms Submit/Send/consent.",
        }
    return {}


def main() -> int:
    try:
        data = json.load(sys.stdin)
    except Exception:
        print("{}")
        return 0
    result = evaluate(data if isinstance(data, dict) else {})
    json.dump(result, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
