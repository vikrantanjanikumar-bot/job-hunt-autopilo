"""Private, restartable alternate-source discovery. No scoring or tracker writes."""
import argparse
import datetime as dt
import hashlib
import json
import re
from pathlib import Path
import time

def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf8")
    for attempt in range(5):  # OneDrive or the virus scanner can hold the file for a moment
        try:
            temp.replace(path)
            break
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.3 * (attempt + 1))

def company_key(value):
    words = re.findall(r"[a-z0-9]+", (value or "").casefold())
    return " ".join(w for w in words if w not in {"limited", "ltd", "private", "pvt", "inc", "llc"})

def enqueue(path, sources, today):
    """Refresh observed gaps; completed tasks have a two-day cooldown."""
    data = json.loads(path.read_text(encoding="utf8")) if path.exists() else {"tasks": {}}
    for company, reason in sources.items():
        for board in ("indeed", "naukri"):
            key = hashlib.sha256((company.casefold() + "|" + board).encode()).hexdigest()[:20]
            task = data["tasks"].setdefault(key, dict(company=company, board=board, status="pending",
                next_due=str(today), attempts=0))
            task.update(reason=reason, last_gap_seen=str(today))
    save(path, data)
    return data

def text(value):
    if value is None:
        return ""
    s = str(value)
    return "" if s.lower() in {"nan", "nat", "none", "<na>"} else s

def collect(path, today, limit=None, scrape=None, pause=time.sleep):
    """One company-name search per task. Preserve uncertain employer matches."""
    if scrape is None:
        from jobspy import scrape_jobs
        scrape = scrape_jobs
    data = json.loads(path.read_text(encoding="utf8"))
    results_path = path.with_name("fallback_vacancies.json")
    prior = json.loads(results_path.read_text(encoding="utf8")) if results_path.exists() else []
    records = {r["url"]: r for r in prior}
    done, stopped = 0, set()
    # Oldest attempts first prevent a repeatedly due first company starving later tasks.
    tasks = sorted(data["tasks"].values(), key=lambda t: (t.get("attempts", 0), t["next_due"], t["company"]))
    for task in tasks:
        if limit is not None and done >= limit:
            break
        if task["next_due"] > str(today) or task["board"] in stopped:
            continue
        if task.get("last_gap_seen", "") < str(today - dt.timedelta(days=7)):
            continue
        kwargs = dict(site_name=[task["board"]], search_term=task["company"], location="India",
                      results_wanted=100, offset=task.get("offset", 0), hours_old=720, verbose=0)
        if task["board"] == "indeed":
            kwargs["country_indeed"] = "india"
        task["attempts"] += 1
        task["last_attempt"] = str(today)
        task["next_due"] = str(today + dt.timedelta(days=2))
        try:
            frame = scrape(**kwargs)
            rows = frame.to_dict(orient="records")
            for row in rows:
                url = text(row.get("job_url"))
                title = text(row.get("title"))
                if not url.startswith(("https://", "http://")) or not title:
                    continue
                company = text(row.get("company"))
                job = dict(company=company, title=title, location=text(row.get("location")),
                    url=url, posted=text(row.get("date_posted")), description=text(row.get("description")),
                    site=task["board"], searched_employer=task["company"],
                    employer_check="exact normalized" if company_key(company) == company_key(task["company"]) else "review",
                    collected_on=str(today), detail_check="alternate source; verify")
                # Keep all employer-match ambiguities instead of deleting by first-word match.
                if url not in records or job["description"]:
                    records[url] = job
            signature = hashlib.sha256("\n".join(sorted(text(r.get("job_url")) for r in rows)).encode()).hexdigest()
            repeated = bool(rows) and task.get("offset", 0) > 0 and task.get("last_page") == signature
            task.update(status="repeated_page" if repeated else "partial" if len(rows) >= 100 else
                        "sample" if rows else "empty_unconfirmed", returned=len(rows), error="", last_page=signature)
            if len(rows) >= 100 and not repeated:
                task["offset"] = task.get("offset", 0) + len(rows)
                task["next_due"] = str(today)
            else:
                task["offset"] = 0
        except Exception as exc:
            task.update(status="error", error=type(exc).__name__)
            stopped.add(task["board"])  # do not hammer a failing board through another employer
        done += 1
        # Output first; if interrupted before queue save, URL dedup makes retry idempotent.
        save(results_path, list(records.values()))
        save(path, data)
        print(json.dumps({k:task.get(k) for k in ("company","board","status","returned","error")}), flush=True)
        if limit is None or done < limit:
            pause(6)
    return dict(tasks_attempted=done, total_records=len(records), output=str(results_path),
                remaining_due=sum(t["next_due"] <= str(today) and t.get("last_gap_seen", "") >= str(today - dt.timedelta(days=7))
                                  for t in data["tasks"].values()))

def gaps(report, page_health):
    result = dict(report.get("browser_only_employers", {}))
    for name, state in report.get("portal_searches", {}).items():
        if state.get("error") or state.get("sample"):
            result[name] = state.get("error") or "partial listing"
    # Import here so this module's queue logic remains independently testable.
    import employer_pages
    for host, state in page_health.items():
        if state.get("error") and host in employer_pages.HOSTS:
            result[employer_pages.HOSTS[host]] = state["error"]
    return result

if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("queue",type=Path)
    parser.add_argument("--max-tasks",type=int,default=None,
                        help="Optional batch size. By default visit every due task once per run.")
    args=parser.parse_args()
    if args.max_tasks is not None and args.max_tasks < 1:
        parser.error("--max-tasks must be positive")
    day=dt.datetime.now(dt.timezone(dt.timedelta(hours=5,minutes=30))).date()
    print(json.dumps(collect(args.queue,day,args.max_tasks)))
