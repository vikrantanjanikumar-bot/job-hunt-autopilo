"""Recover JD evidence from Hunter snapshots without scoring or touching shared state."""
import argparse, json, re, time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import portal_search as ps, employer_watch as ew, hunter_enrichment as he
import posting_guard, hunter, employer_pages
from bs4 import BeautifulSoup

def load(f):
    return json.loads(Path(f).read_text(encoding='utf-8-sig'))

def key(url):
    p=urlsplit(url)
    if p.scheme!='https' or p.netloc!=p.hostname:
        return None
    return hunter.board_id(url) or url

def norm(s):
    return ' '.join(re.findall(r'\w+',str(s).casefold()))

def accept(row,source,method):
    if any(not norm(row.get(k,'')) or norm(row[k])!=norm(source.get(k,'')) for k in ('company','title')):
        return False
    text,check=posting_guard.guard(source.get('description') or '', 'text')
    if not check['verdict'].startswith('posting_guard: clean'):
        return False
    if len(text.strip()) < 800:
        if text.strip():
            row.update(description=text, jd_status='snippet only', reason='snippet only')
            row.pop('jd_evidence', None)
        return False
    if source.get("posting_end"):
        row["posting_end"] = source["posting_end"]
    row.update(description=text,jd_status='source text (verify)',jd_evidence=method)
    return True

def batch(files,limit):
    seen=set()
    rows=[]
    for f in files:
        for i,x in enumerate(load(f)):
            uid=key(x['url'])
            if not uid or uid in seen:continue
            seen.add(uid)
            row = dict(x, snapshot=f.name, source_index=i)
            row.pop('jd_evidence', None)
            if x.get("jd_status") != "needs employer page":
                if not accept(row, x, x.get("jd_evidence") or "existing description"):
                    row.pop("jd_evidence", None)
                    row.setdefault("reason", "existing description needs review")
            rows.append(row)
            if limit and len(rows)>=limit:return rows
    return rows


def chrome_evidence(row, record):
    """Validate visible Chrome job text against the original board row."""
    token = key(row['url']) or ''
    if not token.startswith(('linkedin:', 'indeed:')) or token.split(':')[1] != record['id']:
        return False
    head = record['head']
    if not all(norm(v) and norm(v) in norm(head) for v in
               (row['company'], row['title'], row['location'].split(',')[0])):
        return False
    if not record['closed'] and not re.search(r'\bapply\b', head, re.I):
        return False
    if not accept(row, dict(row, description=record['description']), 'Chrome visible job'):
        return False
    row.pop('reason', None)
    row['board_closed'] = bool(record['closed'])
    if token.startswith('indeed:'):
        pay = re.search(r'\u20b9([\d,]+)\s*[-\u2013]\s*\u20b9([\d,]+)\s+a\s+(month|year)', head, re.I)
        if pay:
            upper = int(pay[2].replace(',', ''))
            row.update(salary=pay[0], max_annual_inr=upper*(12 if pay[3].lower()=='month' else 1))
    return True

def indeed_evidence(row, record):
    """Accept a saved connector result only for the same Indeed posting."""
    token = key(row.get('url', '')) or ''
    jid = str(record.get('jobId') or record.get('id') or '').lower()
    if not token.startswith('indeed:') or token.split(':', 1)[1] != jid:
        return False
    if record.get('url') and key(record['url']) != token:
        return False
    if not norm(row.get('location')) or norm(row.get('location')) != norm(record.get('location')):
        return False
    if not accept(row, record, 'Indeed connector export'):
        return False
    if record.get('closed') is True:
        row['board_closed'] = True
    if record.get('posting_end'):
        row['posting_end'] = record['posting_end']
    return True


def cached(rows,files):
    index=defaultdict(list)
    for f in files:
        for x in load(f):
            if x.get('jd_evidence') and x['jd_evidence'].endswith('.json'):continue
            if not x.get('description') or (x.get('expires') and str(x['expires'])[:10]<time.strftime('%Y-%m-%d')):continue
            uid=key(x['url']) if x.get('url') else 'linkedin:'+str(x.get('id'))
            if uid:index[uid].append((x,f.name))
    for x in rows:
        if x.get("jd_evidence"):continue
        for src,label in index[key(x['url'])]:
            if accept(x,src,label):
                if src.get('jd_evidence') == 'Chrome visible job':
                    for field in ('board_closed','salary','max_annual_inr'):
                        if src.get(field) not in (None,''):
                            x[field] = src[field]
                break

def recover(rows,out):
    ps.register_directory(ew.OUT/'careers_directory.csv')
    identified=Path('codex_runs/employer_watch/portal_identification.json')
    if identified.exists():
        for name,meta in load(identified).items():
            if meta.get('status')=='identified' and meta.get('platform')=='successfactors':
                employer_pages.HOSTS.setdefault(urlsplit(meta['ats_url']).hostname,name)
            site=meta.get('site')
            if meta.get('status')=='identified' and site and site[0] in ('workday','phenom','oracle'):
                ps.SITES.setdefault(name,tuple(site))
    sites={s[1]:s for s in ps.SITES.values()}
    groups=defaultdict(list)
    for x in rows:
        if x.get('jd_evidence'):continue
        url=x['url']
        host=urlsplit(url).hostname
        if x['site'].startswith('career-site:') and host in set(sites)|set(employer_pages.HOSTS)|set(ew.FEEDS)|{urlsplit(v).hostname for v in ps.LANDINGS.values()}:
            groups[host].append(x)
    def worker(pair):
        host,items=pair
        site=sites.get(host)
        read=None
        paused=False
        for x in items:
            if paused:
                x['reason']='host paused'
                continue
            tmp=dict(x,description='')
            try:
                if host=='jobs.smartrecruiters.com':
                    ew.smart_details(items)
                    for j in items:
                        if not accept(j,j,'smartrecruiters'):
                            j.update(description='',reason=j.get('detail_check','no text'))
                    break
                if site and site[0] in ('oracle','workday','phenom') and x['site']=='career-site:'+site[0]:
                    uid=x.get('requisition_id','')
                    if not re.fullmatch(r'[\w.-]+',uid):continue
                    tmp['requisition_id']=next((s for s in re.split('[/_]',x['url']) if s.lower()==uid.lower()),uid)
                    read=read or ps.client(host)
                    ps.detail(tmp,site,read)
                else:
                    time.sleep(3)
                    he.extract(tmp,hunter.read_page(x['url']))
                if not accept(x,tmp,'employer detail'):x['reason']='no verified text'
            except (OSError,ValueError,KeyError,IndexError,TypeError,RuntimeError) as exc:
                x['reason']=type(exc).__name__
                paused=isinstance(exc,OSError)
            he.save(out/(host+'.json'),items)
        he.save(out/(host+'.json'),items)
    with ThreadPoolExecutor(6) as pool:list(pool.map(worker,groups.items()))


def naukri_info(row,info):
    uid=key(row['url'])
    if uid!='naukri:'+str(info.get('jobId')):return 'id mismatch'
    if info.get('expired') or info.get('isExpired'):return 'expired'
    text,check=posting_guard.guard(info.get('description') or '', 'html')
    if not check['verdict'].startswith('posting_guard: clean'):return 'guard review'
    src=dict(title=info.get('title'),company=(info.get('companyDetail') or {}).get('name'),description=text)
    if len(text.strip())<200:return 'short text'
    if accept(row,src,'Naukri job details'):return 'read'
    return 'identity review'

def naukri(rows,out):
    from jobspy.naukri import job_page_headers,generate_nkparam,TLSRotating
    import fetch_posting
    path=out/'naukri.json'
    saved={x['url']:x for x in load(path)} if path.exists() else {}
    client=TLSRotating()
    root='https://www.naukri.com/jobapi/v4/job/'
    policy={}
    def robots(u,h):
        if u not in policy:policy[u]=fetch_posting.get(u,h)
        return policy[u]
    for x in rows:
        k=key(x['url'])
        if not k or not k.startswith('naukri:') or x.get('jd_evidence'):continue
        if x['url'] in saved and saved[x['url']].get('jd_evidence'):continue
        uid=k.split(':')[1]
        url=root+uid
        stop=False
        try:
            if not fetch_posting.robots_allows(url,robots):reason='robots';stop=True
            else:
                time.sleep(3)
                r=client.get(url,headers=job_page_headers|{'nkparam':generate_nkparam(uid)},timeout=17,allow_redirects=False)
                if r.status_code!=200:
                    reason='HTTP '+str(r.status_code)
                    stop=r.status_code not in (404,410)
                else:
                    reason=naukri_info(x,r.json()['jobDetails'])
        except Exception as exc:
            reason=type(exc).__name__
            stop=True
        x['reason']=reason
        saved[x['url']]=x
        he.save(path,list(saved.values()))
        if stop:
            for pending in rows:
                if (key(pending['url']) or '').startswith('naukri:') and pending['url'] not in saved:
                    pending['reason']='host paused: '+reason
            break


def board_page(row,html):
    """Require one posting on the requested board and verify title and employer."""
    import datetime as dt
    soup=BeautifulSoup(html,'html.parser')
    canonical=soup.select_one('link[rel=canonical][href]')
    if canonical and key(canonical['href'])!=key(row['url']):return 'canonical mismatch'
    posts=[]
    for tag in soup.select('script[type="application/ld+json"]'):
        try:data=json.loads(tag.get_text())
        except ValueError:continue
        for obj in data if isinstance(data,list) else [data]:
            if isinstance(obj,dict):
                posts.extend(p for p in [obj]+(obj.get('@graph') or []) if isinstance(p,dict) and p.get('@type')=='JobPosting')
    if len(posts)>1:return 'ambiguous postings'
    if posts:
        p=posts[0]
        if p.get('url') and key(p['url'])!=key(row['url']):return 'posting mismatch'
        if p.get('validThrough') and str(p['validThrough'])[:10]<dt.date.today().isoformat():return 'expired'
        company=(p.get('hiringOrganization') or {}).get('name')
        title=p.get('title')
        raw=p.get('description')
    else:
        selectors=('h1','[data-testid="inlineHeader-companyName"]','#jobDescriptionText') if 'indeed' in row['site'] else ('h1','.topcard__org-name-link','.show-more-less-html__markup')
        nodes=[soup.select(s) for s in selectors]
        if any(len(n)!=1 for n in nodes):return 'layout review'
        title,company=(n[0].get_text(' ',strip=True) for n in nodes[:2])
        raw=str(nodes[2][0])
    text,guard=posting_guard.guard(raw or '', 'html')
    if not guard['verdict'].startswith('posting_guard: clean'):return 'guard review'
    if accept(row,dict(company=company,title=title,description=text),'board page'):return 'read'
    return 'identity or text review'

def public_boards(rows,out,reader=hunter.read_page):
    import linkedin_jd
    paused={}
    done=[]
    for x in rows:
        k=key(x['url']) or ''
        if not k.startswith(('indeed:','linkedin:')) or x.get('jd_evidence'):continue
        host=urlsplit(x['url']).hostname
        if k.startswith('linkedin:') and not linkedin_jd.opted_in():paused[host]='disabled'
        if host in paused:
            x['reason']='host paused: '+paused[host]
        else:
            try:
                time.sleep(4)
                x['reason']=board_page(x,reader(x['url']))
            except (OSError,ValueError,TypeError,AttributeError) as e:
                x['reason']=str(e) if isinstance(e,PermissionError) else type(e).__name__
                paused[host]=x['reason']
        done.append(x)
        he.save(out/'public.json',done)


def direct_fallback(rows,out):
    """Read a fixed approved employer detail link only, never a search or application form."""
    approved={}
    checked=[]
    paused=set()
    for x in rows:
        if x.get('jd_evidence') or not x.get('direct_url'):continue
        p=urlsplit(x['direct_url'])
        if p.scheme!='https' or p.netloc not in approved or p.netloc in paused:continue
        if norm(x.get('company'))!=approved[p.netloc]:continue
        if not re.fullmatch(r'/[\w/-]+',p.path) or '/job/' not in p.path:continue
        tmp=dict(x,url='https://'+p.netloc+p.path,description='')
        try:
            if p.hostname.endswith('.myworkdayjobs.com'):
                board=p.path.split('/job/')[0].split('/')[-1]
                tmp['requisition_id']=p.path.split('_')[-1]
                ps.detail(tmp,('workday',p.hostname,board),ps.client(p.hostname))
            elif p.hostname.endswith('.oraclecloud.com'):
                board=p.path.split('/job/')[0].split('/')[-1]
                tmp['requisition_id']=p.path.split('/')[-1]
                ps.detail(tmp,('oracle',p.hostname,board),ps.client(p.hostname))
            else:
                he.extract(tmp,hunter.read_page(tmp['url']))
            if accept(x,tmp,'direct employer link'):checked.append(x)
        except (OSError,ValueError,TypeError,KeyError,IndexError):
            paused.add(p.hostname)
    he.save(out/'direct.json',checked+[r for r in rows if r.get('jd_evidence')=='direct employer link' and r not in checked])

def ended(value, now=None):
    import datetime as dt
    if not value:
        return False
    now = now or dt.datetime.now(dt.timezone.utc)
    try:
        if len(value) == 10:
            return dt.date.fromisoformat(value) < now.date()
        end = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        return end.tzinfo is not None and end <= now
    except (ValueError, TypeError):
        return False


def finish(rows,out):
    byurl={r['url']:r for r in rows}
    for f in [out/'public.json',out/'naukri.json',out/'direct.json',*out.glob('*.*.json')]:
        if not f.exists():continue
        for item in load(f):
            row=byurl.get(item['url'])
            if row is None or row.get('jd_evidence'):continue
            if item.get('jd_evidence') and accept(row,item,item['jd_evidence']):continue
            row['reason']=item.get('reason') or 'no confirmed description'
    ready=[]
    pending=[]
    nk=load(out/'naukri.json') if (out/'naukri.json').exists() else []
    stopped=nk and nk[-1].get('reason') not in ('read','expired','short text','identity review','guard review','id mismatch','HTTP 404','HTTP 410')
    for row in rows:
        if row.get('jd_evidence'):
            row.pop('reason',None)
            row['review']=(row.get('review') or '').replace('JD pending','JD recovered (check live)')
            ready.append(row)
        else:
            if stopped and (key(row['url']) or '').startswith('naukri:'):
                row.setdefault('reason','host paused: '+str(nk[-1].get('reason')))
            row.setdefault('reason','no approved reader or paused')
            pending.append(row)
    import discover, screen_jobs
    threshold = screen_jobs.min_lpa_threshold()
    tracker=discover.load_tracker()
    excluded=[]
    queue=[]
    review=[]
    seen_text={}
    for x in ready:
        pay = screen_jobs._low_pay_label(x, threshold)
        if x.get('board_closed'):
            x['hold'] = 'board closed'
            excluded.append(x)
            continue
        if pay or ended(x.get("posting_end") or x.get("expires")):
            x["hold"] = "posting ended" if not pay else "below pay floor: " + pay
            excluded.append(x)
            continue
        signature=tuple(norm(x.get(field,'')) for field in ('company','location','description'))
        match=discover.in_tracker(x['company'],x['title'],tracker,x)
        if match:x['tracker_check']=match
        reason=x.get('tracker_check') or ''
        if not x.get('location'):reason='location missing'
        if 'possible repost' in x.get('review','') or 'review J' in x.get('review',''):
            reason=reason or 'prior duplicate warning'
        if signature in seen_text:
            reason=reason or 'same employer, location and text; check requisitions'
            x['possible_repeat_of']=seen_text[signature]
        if reason:
            review.append(dict(x,hold=reason))
        else:
            seen_text[signature]=x['url']
            queue.append(x)
    he.save(out/'excluded.json',excluded)
    he.save(out/'scoring_input.json',queue)
    he.save(out/'review.json',review)
    he.save(out/'results.json',rows)
    he.save(out/'ready.json',ready)
    he.save(out/'pending.json',pending)
    import csv
    with (out/'coverage.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['Source','Input','With JD','For scoring','Hold','Excluded','Pending'])
        for site in sorted({x['site'] for x in rows}):
            writer.writerow([site]+[sum(x['site']==site for x in group)
                                    for group in (rows,ready,queue,review,excluded,pending)])
    print(f'{len(rows)} jobs, {len(ready)} with text, {len(queue)} for scoring, {len(review)} review, {len(excluded)} excluded, {len(pending)} unresolved')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('out',type=Path)
    p.add_argument('files',nargs='+',type=Path,help='Newest snapshot first')
    p.add_argument('--limit',type=int)
    p.add_argument('--indeed-details',type=Path,help='Saved Indeed connector results (JSON list)')
    p.add_argument('--live',action='store_true')
    p.add_argument('--resume',action='store_true')
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    rows=batch(a.files,a.limit)
    cache=Path('codex_runs/employer_watch/handoff/ready_for_verifier.json')
    recent=[f for f in Path('discovery').glob('linkedin_jd_*.json') if time.time()-f.stat().st_mtime<7*86400]
    recent.extend(f for f in Path('codex_runs/hunt_all').glob('*/jd_*/ready.json') if time.time()-f.stat().st_mtime<7*86400 and f.parent!=a.out and not f.parent.samefile(a.out))
    chrome_files = sorted(Path('codex_runs').glob('chrome_jd_*/verified_chrome.json'),reverse=True)
    chrome_files = [f for f in chrome_files if time.time()-f.stat().st_mtime < 48*3600]
    if a.indeed_details:
        records = load(a.indeed_details)
        if not isinstance(records, list):
            p.error('--indeed-details must contain a JSON list')
        for row in rows:
            for record in records:
                if isinstance(record, dict) and indeed_evidence(row, record):
                    break
    cached(rows,[*chrome_files,*a.files,*recent,*([cache] if cache.exists() else [])])
    original=a.out/'batch.json'
    if original.exists():
        prior=load(original)
        identity=lambda items:[tuple(x.get(k) for k in ('url','title','company','location','snapshot','source_index')) for x in items]
        if not a.resume or identity(prior)!=identity(rows):
            p.error('Use a fresh output folder or --resume with unchanged inputs')
        rows=prior
    elif any(a.out.iterdir()):
        p.error('Use a new or empty output folder')
    he.save(original,rows)
    if a.live:
        if a.resume:
            finish(rows,a.out)
        with ThreadPoolExecutor(3) as pool:
            futures=[pool.submit(fn,rows,a.out) for fn in (recover,public_boards,naukri)]
            for f in futures:f.result()
        direct_fallback(rows,a.out)
    finish(rows,a.out)
    allrows=load(a.files[0])
    for x in rows:
        if x['snapshot']==a.files[0].name and x.get('jd_evidence'):
            allrows[x['source_index']]=x
    he.save(a.out/a.files[0].name,allrows)

if __name__=='__main__':main()
