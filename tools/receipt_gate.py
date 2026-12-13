"""Read-only Gmail reconciliation before any application retry. See docs/RECEIPTS.md."""
import argparse
import datetime as dt
import email.utils
import json
import os
from pathlib import Path
import re
import sys
import subprocess
import tempfile
import time
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "discovery" / "receipt_checks"
ACK = re.compile(
    r"\b(?:application (?:has been |was |is |successfully )?(?:received|submitted|sent to)"
    r"|(?:we (?:have )?|we ve )received your (?:job )?application"
    r"|thank (?:you|s) for applying|thanks for applying"
    r"|resume has been successfully submitted|application confirmation)\b")
NEGATIVE = re.compile(r"\b(?:incomplete|unsuccessful|unsent|failed|not received|not submitted|"
                      r"finish your application|complete your application|saved draft|"
                      r"verification code|one time|job alert|application was viewed)\b")


def norm(text):
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold()))


def contains(text, term):
    return bool(norm(term)) and " " + norm(term) + " " in " " + text + " "


def timestamp(value):
    if isinstance(value, (float, int)):
        return value / 1000 if value > 10**11 else value
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        parsed = email.utils.parsedate_to_datetime(value)
    if not parsed or parsed.tzinfo is None:
        raise ValueError("Timezone required")
    return parsed.timestamp()


def match(state, message, now):
    """No fuzzy auto-confirmation. Require time, trusted sender, receipt wording and job evidence."""
    sent = timestamp(message.get("email_ts") or message.get("date") or "")
    if not state["started"] - 120 <= sent <= now + 60:
        return "ignore"
    sender = message.get("from_") or message.get("from") or ""
    address = re.search(r"[\w.+-]+@([\w.-]+)", sender)
    domain = address[1].lower() if address else ""
    subject = norm(message.get("subject") or "")
    body = norm((message.get("snippet") or "")[:1500])
    text = subject + " " + body
    if not ACK.search(subject) and not ACK.search(body[:350]):
        return "ignore"
    employer = norm(state["employer"].split("(")[0])
    if not (contains(norm(sender + " " + subject), employer) or contains(body, employer)):
        return "review" if domain in state["domains"] and contains(body, state["role"]) else "ignore"
    if not domain or domain not in state["domains"] or NEGATIVE.search(text):
        return "review"
    req = state["req"]
    if req:
        if not contains(subject + " " + body[:350], req):
            return "review"
    elif not contains(subject + " " + body[:350], state["role"]):
        return "review"
    if not message.get("thread_id"):
        return "review"
    return "confirmed"


def reconcile(state, messages, now):
    if state.get("status") == "confirmed":
        return state
    status = "empty"
    hits = set()
    for message in messages:
        verdict = match(state, message, now)
        if verdict == "confirmed":
            hits.add(message["thread_id"])
        elif verdict == "review":
            status = "review"
    if len(hits) == 1:
        return dict(state, status="confirmed", thread_id=next(iter(hits)), checked=now)
    if hits or state.get("status") == "review":
        status = "review"
    return dict(state, status=status, checked=now)


def search_query(started):
    return (f'in:anywhere -in:sent -in:drafts after:{int(started)-121} '
            '{application "thank you for applying" "thanks for applying" "resume has been successfully submitted"}')


def api_mail(credentials, query):
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from alert_import import gmail_pages, _normalize_message
    creds = Credentials.from_authorized_user_file(
        credentials, ["https://www.googleapis.com/auth/gmail.readonly"])
    service = build("gmail", "v1", credentials=creds, cache_discovery=False).users().messages()
    for mid in gmail_pages(service, query):
        msg = service.get(userId="me", id=mid, format="full").execute()
        data = _normalize_message(msg)
        body = data["body"] or re.sub(r"<[^>]+>", " ", data["html"])
        yield dict(thread_id=msg["threadId"], email_ts=int(msg["internalDate"]),
                   subject=data["subject"], snippet=body, **{"from": data["from"]})


def read_mail(args, state):
    if args.connector:
        batch = json.load(sys.stdin)
        if (batch.get("complete") is not True or batch.get("next_page_token")
                or batch.get("nextPageToken") or not isinstance(batch.get("emails"), list)
                or batch.get("job") != args.job or batch.get("error")
                or batch.get("query") != search_query(state["started"])
                or not max(state["started"], time.time() - 120) <= timestamp(batch["searched_at"]) <= time.time()+5):
            raise ValueError("Incomplete or stale Gmail check")
        return batch["emails"]
    credential = args.gmail_api or os.environ.get("JOB_GMAIL_READONLY_FILE")
    if not credential:
        raise RuntimeError("Use the Gmail connector")
    return api_mail(credential, search_query(state["started"]))


def save(path, state):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf8") as f:
        json.dump(state, f, indent=2)
    Path(f.name).replace(path)


def retry_allowed(state, now, portal_clear, authorized):
    return (state["status"] == "empty" and now - state["last_attempt"] >= 900
            and 0 <= now - state["checked"] <= 120 and portal_clear and authorized)


def run(args, path):
    now = time.time()
    if not path.exists():
        if args.action != "begin":
            raise ValueError("Missing attempt")
        sheet = json.loads((ROOT / "discovery" / "answers" / (args.job + ".json")).read_text(encoding="utf8"))
        started = timestamp(args.at) if args.at else now
        if (sheet["job"] != args.job or not args.domain or started > now
                or not norm(sheet["role"]) or not norm(sheet["employer"].split("(")[0])):
            raise ValueError("Invalid attempt details")
        state = dict(job=args.job, employer=sheet["employer"], role=sheet["role"],
                     domains=[x.lower() for x in args.domain], req=args.req or "",
                     started=started, last_attempt=started, attempts=1, status="pending", reserved=0 if args.at else now)
        save(path, state)
        print("Recorded attempt. This does not grant submission permission.")
        return 0
    state = json.loads(path.read_text(encoding="utf8"))
    if state["job"] != args.job:
        raise ValueError("Wrong job")
    if state["status"] == "confirmed":
        print("CONFIRMED - do not retry. See private receipt record.")
        return 10
    if args.action == "consume":
        reserved = state.pop("reserved", 0)
        if state["status"] == "pending" and 0 <= now - reserved <= 300:
            save(path, state)
            print("Reservation consumed. Existing submission controls still apply.")
            return 0
        # A second click checks Gmail, but cannot create its own reservation.
    print(search_query(state["started"]))
    if args.action == "query":
        return 0
    # Checking for a receipt ends any outstanding click reservation.
    state.pop("reserved", None)
    save(path, state)
    # Calling begin twice is itself a retry request. Never reset the original timestamp.
    now = time.time()
    state = reconcile(state, read_mail(args, state), now)
    save(path, state)
    if state["status"] == "confirmed":
        print("CONFIRMED - do not retry. See private receipt record.")
        return 10
    if args.action == "retry" and retry_allowed(state, time.time(), args.portal_clear, args.authorized):
        save(path, dict(state, attempts=state["attempts"] + 1, last_attempt=time.time(), status="pending", reserved=time.time()))
        print("Fresh check complete. Retry recorded. Existing submission controls still apply.")
        return 0
    print("HOLD - " + state["status"] + ". Check portal history and Gmail before retry.")
    return 20


def submit_block(data, consume=None):
    """Pre-tool adapter for Chrome. Keep the existing confirmation prompt on success."""
    tool = data.get("tool_name", "")
    inp = data.get("tool_input") or {}
    batch = tool.endswith("__browser_batch")
    if not batch and not tool.endswith(("__computer", "__form_input")):
        return ""
    items = [a.get("input") or {} for a in inp.get("actions", [])] if batch else [inp]
    for item in items:
        summary = str(item.get("action_summary", ""))
        if not re.search(r"\b(?:submit|resubmit|re-?apply|send application)\b", summary, re.I):
            continue
        if re.search(r"\b(?:do not|without|before|never) submit\b", summary, re.I):
            continue
        jobs = re.findall(r"\bJ\d+\b", summary.upper())
        if not jobs and not re.search(r"\b(?:application|retry|resubmit|re-?apply)\b", summary, re.I):
            continue  # unrelated login, consent or verification prompt
        if batch or len(jobs) != 1:
            return "Use one application action with exactly one Job ID after receipt preflight."
        if consume is None:
            try:
                code = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve()),
                                       "consume", jobs[0]], capture_output=True, timeout=6).returncode
            except (OSError, subprocess.TimeoutExpired):
                return "Receipt check unavailable. Hold and reconcile Gmail."
        else:
            code = consume(jobs[0])
        if code:
            return jobs[0] + ": hold submission. Check receipt_gate status and Gmail before retry."
    return ""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["begin", "query", "check", "retry", "consume"])
    parser.add_argument("job", type=str.upper)
    parser.add_argument("--domain", action="append", help="Exact verified receipt sender domain")
    parser.add_argument("--req", help="Confirmed employer requisition number")
    parser.add_argument("--at", help="Recover earlier attempt, ISO timestamp with offset")
    parser.add_argument("--connector", action="store_true", help="Fresh Gmail connector response on stdin")
    parser.add_argument("--gmail-api", help="Private authorized-user file for read-only Gmail")
    parser.add_argument("--portal-clear", action="store_true", help="Verified explicit non-submission")
    parser.add_argument("--authorized", action="store_true", help="Candidate authorized this retry")
    args = parser.parse_args()
    if not re.fullmatch(r"J[0-9]+", args.job):
        parser.error("Expected a job ID")
    STATE.mkdir(parents=True, exist_ok=True)
    lock = STATE / (args.job + ".lock")
    try:
        lock.touch(exist_ok=False)
    except FileExistsError:
        print("HOLD - concurrent or interrupted check")
        return 20
    try:
        return run(args, STATE / (args.job + ".json"))
    except Exception as exc:
        print(f"HOLD - receipt check incomplete ({type(exc).__name__}). Use query and read-only Gmail.")
        return 20
    finally:
        lock.unlink()


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.exit(main())
