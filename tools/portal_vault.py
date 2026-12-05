"""Passwords for the candidate's accounts on employers' career sites (stage 6).

    python -I tools/portal_vault.py new example.wd3.myworkdayjobs.com  # make and store a password
    python -I tools/portal_vault.py get example.wd3.myworkdayjobs.com  # print it, to type it
    python -I tools/portal_vault.py list                               # sites and dates, no passwords
    python -I tools/portal_vault.py --test

Used only when CLAUDE.md says "Career-site accounts: ALLOWED" (see docs/ACCOUNTS.md).

- One password per site, never one password for all. A leak at one employer's applicant
  system (it happens) then opens nothing else, and a reset at one site breaks nothing else.
- The vault is a file in your home folder, outside the repository, readable only by you:
  ~/.job-autopilot/portal_vault.json (override with JOB_VAULT). It is never committed, never
  copied to Drive, the tracker, a cloud session or a report. Back it up into your own password
  manager (Google Password Manager: add each site and password) after each new account.
- Job boards and networks are refused: their terms forbid automated use and an account there
  carries your public profile. Those sign-ups stay yours.

Standard library only.
"""
import argparse
import datetime as dt
import json
import os
import secrets
import stat
import string
import sys
import tempfile
from pathlib import Path

BLOCKED = ("linkedin.", "naukri.", "naukrigulf.", "indeed.", "glassdoor.", "foundit.", "monster.",
           "shine.com", "instahyre.", "iimjobs.", "hirist.", "apna.", "google.", "gmail.",
           "microsoft.", "live.com", "outlook.", "facebook.", "nexavern.")
SYMBOLS = "!@#$%*-_+?"


def vault_path():
    return Path(os.environ.get("JOB_VAULT") or Path.home() / ".job-autopilot" / "portal_vault.json")


def clean_host(host):
    host = host.strip().lower()
    for prefix in ("https://", "http://"):
        if host.startswith(prefix):
            host = host[len(prefix):]
    return host.split("/")[0]


def check_host(host):
    if not host or "." not in host:
        sys.exit("Give the site's host name, e.g. example.wd3.myworkdayjobs.com")
    if any(b in host for b in BLOCKED):
        sys.exit(f"{host}: job boards, networks and mail accounts are the candidate's own sign-ups. Refused.")


def make_password(length=20):
    """Meets the usual applicant-system rules: upper, lower, digit, symbol, no spaces."""
    pool = string.ascii_letters + string.digits + SYMBOLS
    while True:
        pw = "".join(secrets.choice(pool) for _ in range(length))
        if (any(c.islower() for c in pw) and any(c.isupper() for c in pw)
                and any(c.isdigit() for c in pw) and any(c in SYMBOLS for c in pw)
                and pw[0].isalnum()):
            return pw


def load():
    path = vault_path()
    if not path.exists():
        return {}
    mode = stat.S_IMODE(path.stat().st_mode)
    if os.name == "posix" and mode & 0o077:
        sys.exit(f"{path} can be read by others (mode {oct(mode)}). Run: chmod 600 {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def save(data):
    path = vault_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        os.chmod(path.parent, 0o700)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".vault-")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1)
    if os.name == "posix":
        os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("action", nargs="?", choices=["new", "get", "list", "note"])
    ap.add_argument("host", nargs="?")
    ap.add_argument("--email", default="", help="the sign-in email used (the candidate's own)")
    ap.add_argument("--text", default="", help="with note: e.g. 'verified 5 Dec', 'reset 9 Dec'")
    ap.add_argument("--test", action="store_true")
    args = ap.parse_args(argv)
    if args.test:
        return self_test()
    if args.action == "list":
        for host, rec in sorted(load().items()):
            print(f"{host} | {rec.get('email', '')} | created {rec.get('created', '')} | {rec.get('note', '')}")
        return
    if not args.action:
        ap.error("action needed")
    host = clean_host(args.host or "")
    check_host(host)
    data = load()
    if args.action == "new":
        if host in data:
            sys.exit(f"{host} already has a password (created {data[host]['created']}). Use get.")
        data[host] = {"email": args.email, "created": dt.date.today().isoformat(),
                      "password": make_password(), "note": "created, not yet verified"}
        save(data)
        print(data[host]["password"])
    elif args.action == "get":
        if host not in data:
            sys.exit(f"No password for {host}. The account was made by the candidate or does not exist.")
        print(data[host]["password"])
    elif args.action == "note":
        if host not in data:
            sys.exit(f"No entry for {host}.")
        data[host]["note"] = args.text
        save(data)


def self_test():
    import contextlib
    import io
    with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
        os.environ["JOB_VAULT"] = str(Path(d) / "v" / "vault.json")
        main(["new", "https://example.wd3.myworkdayjobs.com/ExternalCareerSite", "--email", "me@example.com"])
        rec = load()["example.wd3.myworkdayjobs.com"]
        assert len(rec["password"]) == 20 and rec["email"] == "me@example.com"
        assert stat.S_IMODE(vault_path().stat().st_mode) == 0o600
        main(["new", "sample.wd3.myworkdayjobs.com"])
        a, b = (load()[h]["password"] for h in ("example.wd3.myworkdayjobs.com", "sample.wd3.myworkdayjobs.com"))
        assert a != b
        for bad in ("www.naukri.com", "linkedin.com"):
            try:
                main(["new", bad])
            except SystemExit as e:
                assert "Refused" in str(e)
            else:
                raise AssertionError(bad)
        del os.environ["JOB_VAULT"]
    print("self-test passed (unique passwords, 0600 file, job boards refused)")


if __name__ == "__main__":
    main()
