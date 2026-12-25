"""Private issuer directory integration. A page response is never a vacancy scan."""
import csv
import datetime as dt
import hashlib
import json
import re
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser
import time
import requests
from bs4 import BeautifulSoup

UA = 'JobHuntDirectory/1.0 (personal careers link check)'


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def optional(path):
    """Private side files may not exist yet (new installation, separate hunt folder)."""
    return read(path) if path.is_file() else []


def write(path, rows):
    tmp = path.with_suffix(".part")
    with tmp.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


def key(name):
    return " ".join(name.casefold().split())


def merge(source, portals, targets, review):
    """Only explicit identity decisions or exact labels. Never infer from a suffix."""
    index = {key(r["employer"]): r for r in portals}
    watched = {key(r["employer"]) for r in targets}
    records = []
    for r in source:
        url = r["careers_url"].strip()
        if not url:
            continue
        choice = review.get(r["symbol"], {})
        alias = choice.get("alias") or ""
        if alias and key(alias) not in index:
            raise ValueError("unknown reviewed alias " + alias)
        label = alias or r["employer"]
        existing = index.get(key(label))
        selected = bool(choice.get("priority")) and choice.get("approved_url") == url
        if not existing:
            existing = dict(employer=label, careers_url=url, check=r["status"],
                            scope="NSE " + r["sector"], hunter="Private directory only",
                            feed="", reviewed=r["checked"], reference_only="")
            portals.append(existing)
            index[key(label)] = existing
        elif not existing["careers_url"]:
            existing["careers_url"] = url
        label = existing["employer"]
        dest = existing["careers_url"]
        group = choice.get("group") or dest.rstrip("/")
        if selected and key(label) not in watched:
            route = "Note only" if r["ats"] == "google_form" else "Local matches and portal review"
            existing["hunter"] = route
            targets.append(dict(employer=label, last_seen_job_id="", last_seen_role="",
                                last_seen_location="", latest_source_or_portal_url=dest,
                                host=urlsplit(dest).hostname or "", portal_type="NSE " + r["ats"],
                                daily_scan_route=route))
            watched.add(key(label))
        records.append(dict(symbol=r["symbol"], employer=r["employer"], target=label,
                            priority=choice["priority"] if selected else "", ats=r["ats"],
                            sector=r["sector"], city=r["city"], state=r["state"],
                            source_url=url, careers_url=dest, group=group, status=r["status"],
                            approved=selected and dest == url and r["status"] == "ok"))
    return records


def integrate(folder):
    base = folder / "employer_portals.csv"
    watch = sorted(folder.glob("company_portal_watchlist*.csv"))[-1]
    decisions = optional(folder / "issuer_review.csv")
    portals, targets = read(base), read(watch)
    rows = merge(read(folder / "careers_directory.csv"), portals, targets,
                 {r["symbol"]: r for r in decisions})
    if not rows or len({r["symbol"] for r in rows}) != len(rows):
        raise ValueError("missing or duplicate issuer data")
    write(base, portals)
    write(watch, targets)
    write(folder / "issuer_links.csv", rows)
    return rows


def check(url, get=requests.get, pause=time.sleep):
    link = urlsplit(url)
    if (link.scheme != "https" or not link.hostname or link.netloc not in (link.hostname, link.hostname + ":443")
            or not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", link.hostname)
            or re.search(r"login|challenge|/apply|/form|\.js$|\.css$", url, re.I)):
        return "manual only", ""
    def fetch(address):
        with get(address, headers={"User-Agent": UA}, allow_redirects=False, timeout=8, stream=True) as r:
            if r.status_code != 200:
                return r.status_code, ""
            data = r.raw.read(1500001, decode_content=True)
            if len(data) > 1500000:
                raise ValueError("oversize")
            return 200, data.decode("utf-8", "replace")
    code, raw = fetch("https://" + link.netloc + "/robots.txt")
    if code not in (200, 404) or "<html" in raw.lower():
        return "robots unavailable " + str(code), ""
    policy = RobotFileParser()
    policy.parse(raw.splitlines())
    if not policy.can_fetch(UA, url):
        return "robots denied", ""
    pause(max(3, policy.crawl_delay(UA) or 0))
    code, raw = fetch(url)
    if code != 200:
        return "HTTP " + str(code), ""
    text = BeautifulSoup(raw, "html.parser").get_text(" ", strip=True)
    if re.search("captcha|access denied|verify you are human|just a moment", text, re.I):
        return "challenge", ""
    if len(text) < 120 or not re.search(r"career|vacanc|opening|join us|job|work with us|resume", text, re.I):
        return "unconfirmed page", ""
    return "page only", hashlib.sha256(text.encode()).hexdigest()


def monitor(folder, reports, today, existing, budget=16, reader=check):
    file = folder / "issuer_links.csv"
    if not file.exists():
        return {}, {}
    rows = read(file)
    pins = {r["symbol"]: r["approved_url"] for r in optional(folder / "issuer_review.csv")}
    cache = reports / "issuer_checks.json"
    state = json.loads(cache.read_text(encoding="utf8")) if cache.exists() else {}
    used = sum(v["day"] == str(today) for v in state.values())
    groups, notes, hosts = {}, {}, set()
    for r in sorted(rows, key=lambda r: (r["priority"] or "Z", r["symbol"])):
        if not r["priority"]:
            continue
        label = key(r["target"])
        if label in existing:
            notes[label] = "existing search - see direct scan"
            continue
        if r["ats"] == "google_form":
            notes[label] = "form - note only"
            continue
        if r["approved"] != "True" or pins.get(r["symbol"]) != r["careers_url"]:
            notes[label] = "existing link retained or review required"
            continue
        groups.setdefault(r["group"], []).append(r)
    for group, entries in sorted(groups.items(), key=lambda item: (
            state.get(item[0], {}).get("day", ""), item[1][0]["priority"], item[1][0]["symbol"])):
        first = entries[0]
        url = first["careers_url"]
        host = urlsplit(url).hostname
        previous = state.get(group, {})
        status = "queued"
        if previous.get("day") == str(today):
            status = previous["result"]
        elif previous and (today - dt.date.fromisoformat(previous["day"])).days < 14:
            status = "last " + previous["day"] + " " + previous["result"]
        elif used < budget and host not in hosts:
            hosts.add(host)
            try:
                status, digest = reader(url)
            except (requests.RequestException, ValueError, OSError) as exc:
                status, digest = type(exc).__name__, ""
            if digest and previous.get("hash"):
                status += " changed" if digest != previous["hash"] else " unchanged"
            state[group] = dict(day=str(today), result=status, hash=digest or previous.get("hash",""))
            tmp = cache.with_suffix(".part")
            tmp.write_text(json.dumps(state, indent=1), encoding="utf8")
            tmp.replace(cache)
            used += 1
        for i, row in enumerate(entries):
            notes[key(row["target"])] = status if not i else "shared with " + first["symbol"]
    current = [s["result"] for s in state.values() if s["day"] == str(today)]
    return notes, dict(selected=sum(bool(r["priority"]) for r in rows), attempts=len(current),
                       readable=sum(s.startswith("page only") for s in current))
