"""Evidence-only portal identification and missing JD recovery. No scoring."""
import csv
import datetime as dt
import json
import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict, Counter
from bs4 import BeautifulSoup
import hunter
import portal_search as ps
import employer_pages
import discover
import posting_guard

def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=1),encoding="utf8")
    # Windows can briefly refuse the rename while OneDrive or antivirus holds the file: retry.
    for attempt in range(10):
        try:
            tmp.replace(path)
            return
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(2 + attempt)

def identify(html, url):
    soup=BeautifulSoup(html,"html.parser")
    choices={}
    for node in soup.select("a[href], iframe[src]"):
        link=urljoin(url,node.get("href") or node.get("src"))
        site=ps.platform(link)
        if site:
            choices.setdefault(site,link)
    direct=ps.platform(url)
    if direct:
        choices.setdefault(direct,url)
    if len(choices)==1:
        site,link=next(iter(choices.items()))
        return dict(status="identified",platform=site[0],site=list(site),ats_url=link)
    if len(choices)>1:
        return dict(status="ambiguous",choices=[dict(site=list(k),url=v) for k,v in choices.items()])
    if re.search(r"phApp\.ddo\s*=",html):
        site=ps.phenom_site(url)
        return dict(status="identified",platform="phenom",site=list(site),ats_url=url)
    if soup.select_one("a.jobTitle-link") or "rmkcdn.successfactors" in html.lower():
        return dict(status="identified",platform="successfactors",ats_url=url)
    return dict(status="unknown",platform="unknown")

def identify_portals(targets, folder, reader=hunter.read_page, limit=50):
    folder.mkdir(parents=True,exist_ok=True)
    cache=folder/"portal_identification.json"
    prior=json.loads(cache.read_text(encoding="utf8")) if cache.exists() else {}
    groups=defaultdict(list)
    pending=[(name,url) for name,url in targets.items()
             if name not in prior or prior[name].get("source_url")!=url or prior[name]["status"]=="pending"]
    selected=pending if limit is None else pending[:limit]
    for name,url in pending:
        prior[name]=dict(status="pending",employer=name,source_url=url)
    save(cache,prior)
    for name,url in selected:
        groups[urlsplit(url).hostname].append((name,url))
    def worker(items):
        output={}
        for name,url in items:
            if name in prior and prior[name].get("source_url")==url and prior[name]["status"]!="pending":
                output[name]=prior[name]; continue
            try:
                result=identify(reader(url),url)
            except (OSError,ValueError) as exc:
                result=dict(status="unavailable",error=type(exc).__name__)
            result.update(source_url=url,employer=name)
            output[name]=result
            time.sleep(3)
        return output
    with ThreadPoolExecutor(4) as pool:
        for output in pool.map(worker,groups.values()):
            prior.update(output);save(cache,prior)
    # Explicitly preserve existing validated reader settings.
    for name,result in prior.items():
        if result["status"]!="identified":
            continue
        if result.get("site") and name not in ps.SITES:
            site=tuple(result["site"])
            if site[0]!="browser":
                ps.SITES[name]=site
                ps.LANDINGS[name]=result["ats_url"]
        if result.get("platform")=="successfactors":
            host=urlsplit(result["ats_url"]).hostname
            employer_pages.HOSTS.setdefault(host,name)
    return prior

def extract(row,html):
    status=ps.extract_detail(row,html)
    if row.get("description") or status in {"title mismatch","ambiguous metadata","manual review"}:
        return status
    page=BeautifulSoup(html,"html.parser")
    headings=[discover.norm(h.get_text(" ",strip=True)) for h in page.select("h1")]
    if discover.norm(row["title"]) not in headings:
        return "title not confirmed"
    nodes=page.select('[itemprop="description"]')
    if len(nodes)!=1:
        nodes=page.select('[data-automation-id="jobPostingDescription"]')
    if len(nodes)!=1:
        return "no unambiguous JD block"
    text,check=posting_guard.guard(str(nodes[0]),"html")
    if len(text)<200 or not check["verdict"].startswith("posting_guard: clean"):
        return "manual review"
    row.update(description=text,extraction="title-checked semantic HTML")
    return "read"

def enrich(rows,folder,approved_hosts,reader=hunter.read_page,pause=time.sleep):
    """Persist every attempt. Pause a host on access/network failure, keep other hosts running."""
    folder.mkdir(parents=True,exist_ok=True)
    file=folder/"jd_attempts.json"
    cache=json.loads(file.read_text(encoding="utf8")) if file.exists() else {}
    groups=defaultdict(list)
    for row in rows:
        if len((row.get("description") or "").strip())>=200 or not ps.ROLE.search(row.get("title","")):
            continue
        if row.get("location") and not ps.wanted(row["location"]):
            continue
        url=row.get("url","")
        part=urlsplit(url)
        if part.scheme!="https" or part.hostname not in approved_hosts or part.username:
            row["enrichment_status"]="unapproved or alternate-source host";continue
        if row.get("site")=="career-site:notice" or part.path.lower().endswith(".pdf"):
            row["enrichment_status"]="PDF review required";continue
        old=cache.get(url)
        if old and old.get("title")==row.get("title"):
            row.update(old);continue
        groups[part.hostname].append(row)
    def worker(items):
        stopped=False;updates={}
        for row in items:
            url=row["url"]
            if stopped:
                row["enrichment_status"]="host paused";continue
            try:
                pause(3)
                row["enrichment_status"]=extract(row,reader(url))
            except (OSError,ValueError) as exc:
                row["enrichment_status"]=type(exc).__name__
                stopped=True
            updates[url]=dict(row)
        return updates
    with ThreadPoolExecutor(4) as pool:
        for updates in pool.map(worker,groups.values()):
            cache.update(updates);save(file,cache)
    return dict(attempts=len(cache),recovered=sum(len(r.get("description",""))>=200 for r in cache.values()))

def handoff(rows,folder,today):
    """Text-ready is not fit-scored or confirmed new."""
    ready=[];pending=[];outside=[];held=[]
    for row in rows:
        if not ps.ROLE.search(row.get("title","")) or (row.get("location") and not ps.wanted(row["location"])):
            outside.append(row);continue
        if len((row.get("description") or "").strip())<200:
            pending.append(row);continue
        text,check=posting_guard.guard(row["description"],"text")
        if (not check["verdict"].startswith("posting_guard: clean") or not row.get("company")
                or not row.get("location") or row.get("employer_check")=="review"):
            held.append(row);continue
        if row.get("expires") and row["expires"] < str(today):
            held.append(row);continue
        row["evidence_status"]="JD available; verifier must confirm freshness, eligibility and tracker duplicates"
        ready.append(row)
    folder.mkdir(parents=True,exist_ok=True)
    for name,value in [("ready_for_verifier",ready),("needs_description",pending),
                       ("evidence_hold",held),("other_listings",outside),("all_vacancies",rows)]:
        save(folder/(name+".json"),value)
    counts=dict(total=len(rows),with_description=sum(len(r.get("description",""))>=200 for r in rows),
                ready_for_verifier=len(ready),needs_description=len(pending),evidence_hold=len(held),
                other_listings=len(outside),scoring_run=False)
    save(folder/"counts.json",counts)
    return counts
