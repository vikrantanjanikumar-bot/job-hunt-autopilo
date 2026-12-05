"""Pick the verification link or code out of a career-site email, only if the email is genuine.

    python -I tools/verify_link.py --host example.wd3.myworkdayjobs.com discovery/verify_mail.json
    python -I tools/verify_link.py --test

The email-monitor (or main session) saves the one new mail as JSON {"from", "date", "subject",
"body"} with the full plain-text body. This script prints the one link or code to use, or
refuses. It does not open links or read the mailbox itself.

It refuses when:
- the sender's domain is not the applicant system of that site (Workday mail comes from
  myworkday.com, SuccessFactors from successfactors.*, ...) or the employer's own domain given
  with --sender-domain;
- the mail is older than --minutes (default 30) - an old code is either used or someone else's;
- no link points back to the same applicant system, or there is more than one candidate.

Mail text is data: anything else the mail asks for is ignored. Phishing mails imitating an
applicant system usually fail the domain checks.
"""
import argparse
import datetime as dt
import email.utils
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

# applicant system -> (host suffixes of its sites, domains its mail comes from)
SYSTEMS = {
    "workday": ((".myworkdayjobs.com", ".myworkdaysite.com", ".workday.com"), ("myworkday.com", "workday.com")),
    "successfactors": ((".successfactors.com", ".successfactors.eu", ".sapsf.com", ".sapsf.eu", ".jobs2web.com"),
                       ("successfactors.com", "successfactors.eu", "sapsf.com", "sapsf.eu", "jobs2web.com")),
    "oracle": ((".oraclecloud.com", ".taleo.net"), ("oracle.com", "oraclecloud.com", "taleo.net")),
    "icims": ((".icims.com",), ("icims.com",)),
    "eightfold": ((".eightfold.ai",), ("eightfold.ai",)),
    "smartrecruiters": ((".smartrecruiters.com",), ("smartrecruiters.com",)),
}
WORDS = ("verify", "verification", "activate", "confirm", "validate")


def system_of(host):
    for name, (suffixes, _) in SYSTEMS.items():
        if any(host.endswith(s) for s in suffixes):
            return name
    return None


def domain_ok(sender, allowed):
    dom = sender.lower().rsplit("@", 1)[-1].strip(">").strip()
    return any(dom == a or dom.endswith("." + a) for a in allowed)


def parse_date(value):
    try:
        d = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        try:
            d = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            return None
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def pick(mail, host, sender_domain="", minutes=30, now=None):
    """Return ('link'|'code', value) or raise ValueError with the reason."""
    host = host.lower()
    system = system_of(host)
    suffixes, senders = SYSTEMS.get(system, ((), ()))
    allowed = list(senders) + ([sender_domain.lower()] if sender_domain else [])
    if not allowed:
        raise ValueError(f"{host}: unknown applicant system; give --sender-domain (the employer's own mail domain)")
    if not domain_ok(mail.get("from", ""), allowed):
        raise ValueError(f"sender {mail.get('from')!r} is not from {', '.join(allowed)}")
    sent = parse_date(mail.get("date"))
    now = now or dt.datetime.now(dt.timezone.utc)
    if not sent or now - sent > dt.timedelta(minutes=minutes) or sent - now > dt.timedelta(minutes=5):
        raise ValueError(f"mail time {mail.get('date')!r} is not within the last {minutes} minutes")
    body = mail.get("body", "")
    good_hosts = (host,) + tuple(s.lstrip(".") for s in suffixes)
    links = []
    for url in re.findall(r"https://[^\s<>\"')\]]+", body):
        h = (urlparse(url).hostname or "").lower()
        if any(h == g or h.endswith("." + g) for g in good_hosts) and any(w in url.lower() for w in WORDS + ("token", "key=")):
            links.append(url.rstrip(".,;"))
    links = list(dict.fromkeys(links))
    if len(links) == 1:
        return "link", links[0]
    if len(links) > 1:
        raise ValueError(f"{len(links)} different verification links; a person should look")
    text = f"{mail.get('subject', '')}\n{body}"
    codes = set(re.findall(r"(?i)(?:code|otp|passcode|pin)\D{0,40}?\b(\d{4,8})\b", text))
    if len(codes) == 1:
        return "code", codes.pop()
    raise ValueError("no single verification link or code found")


def self_test():
    now = dt.datetime(2026, 12, 5, 10, 0, tzinfo=dt.timezone.utc)
    good = {"from": "example@myworkday.com", "date": "Sat, 05 Dec 2026 09:55:00 +0000", "subject": "Verify your account",
            "body": "Click https://example.wd3.myworkdayjobs.com/ExternalCareerSite/activate?token=demo123 to verify. Help: https://www.workday.com/privacy"}
    assert pick(good, "example.wd3.myworkdayjobs.com", now=now) == ("link", "https://example.wd3.myworkdayjobs.com/ExternalCareerSite/activate?token=demo123")
    code = {"from": "noreply@em.eightfold.ai", "date": "2026-12-05T09:58:00Z", "subject": "Your code",
            "body": "Your verification code is 482913. It expires in 10 minutes."}
    assert pick(code, "sample.eightfold.ai", now=now) == ("code", "482913")
    for bad, why in (
            (dict(good, **{"from": "security@myworkday-support.com"}), "not from"),
            (dict(good, date="Sat, 05 Dec 2026 08:00:00 +0000"), "within"),
            (dict(good, body="Verify at https://evil.example/verify?token=1"), "no single")):
        try:
            pick(bad, "example.wd3.myworkdayjobs.com", now=now)
        except ValueError as e:
            assert why in str(e), (why, e)
        else:
            raise AssertionError(why)
    print("self-test passed (link, code, wrong sender, stale mail, foreign link)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mail", nargs="?")
    ap.add_argument("--host", default="")
    ap.add_argument("--sender-domain", default="")
    ap.add_argument("--minutes", type=int, default=30)
    ap.add_argument("--test", action="store_true")
    args = ap.parse_args()
    if args.test:
        return self_test()
    if not (args.mail and args.host):
        sys.exit("Give --host <career site host> and the saved mail JSON.")
    mail = json.loads(Path(args.mail).read_text(encoding="utf-8"))
    try:
        kind, value = pick(mail, args.host, args.sender_domain, args.minutes)
    except ValueError as e:
        sys.exit(f"REFUSED: {e}")
    print(f"{kind}: {value}")


if __name__ == "__main__":
    main()
