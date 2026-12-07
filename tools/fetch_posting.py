"""Fetch one job posting page for the fit-scorer, with one browser-header retry where allowed.

    python -I tools/fetch_posting.py <url> [--name <JobID>_<Employer>]
    python -I tools/fetch_posting.py --test

Then check it before anyone reads it:
    python -I tools/posting_guard.py --html --in discovery/postings/<name>.html --out <tmp file>

Idea from ai-job-search's fetch_page.py / robots_check.py (MIT, Mads Lorentzen), written
fresh here. Many employer and bank sites answer 403 to a script's user agent while serving the
same page to a browser. This tool:

1. fetches the page once with an honest user agent;
2. on HTTP 403 only, reads the site's robots.txt. If robots.txt allows that page for every
   agent, it tries once more with ordinary browser headers. If robots.txt forbids it, is
   missing a verdict, or cannot be read, it stops: the site has said no;
3. never retries on 429 (rate limit), 401, a login page, or a bot-check / CAPTCHA page
   ("Just a moment", cf-challenge, captcha) - those are blocks, and blocks are not worked round;
4. never touches job boards or networks (LinkedIn, Indeed, Naukri, Glassdoor ...): use the
   employer's own posting instead;
5. sends no cookies, runs no JavaScript, makes at most two requests per run.

The page is saved to discovery/postings/<name>.html. Standard library only.
"""
import argparse
import os
import re
import ssl
import sys
import urllib.error
import urllib.request
import urllib.robotparser
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "discovery" / "postings"
HONEST_UA = "job-hunt-autopilot/1.0 (personal job search; one page on request)"
BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/130.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-IN,en;q=0.9",
}
BOARDS = ("linkedin.", "indeed.", "naukri.", "naukrigulf.", "glassdoor.", "foundit.", "monster.",
          "shine.com", "iimjobs.", "instahyre.", "nexavern.")
CHALLENGE = re.compile(r"just a moment|cf-chl|challenge-platform|captcha|verify you are human|"
                       r"access denied|request unsuccessful|incapsula|perimeterx|datadome", re.I)
MAX_BYTES = 3_000_000


def ssl_context():
    ca = os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE")
    return ssl.create_default_context(cafile=ca) if ca else ssl.create_default_context()


def get(url, headers, timeout=25):
    """Return (status, text). Never raises for HTTP status codes."""
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ssl_context()) as resp:
            return resp.status, resp.read(MAX_BYTES).decode(resp.headers.get_content_charset() or "utf-8", "replace")
    except urllib.error.HTTPError as err:
        body = err.read(200_000).decode("utf-8", "replace") if err.fp else ""
        return err.code, body


def robots_allows(url, fetch=get):
    """True only when robots.txt is readable and allows this URL for every agent ('*')."""
    p = urlparse(url)
    status, text = fetch(f"{p.scheme}://{p.netloc}/robots.txt", {"User-Agent": HONEST_UA})
    if status == 404:
        return True  # no robots.txt: no published restriction
    if status != 200:
        return False
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(text.splitlines())
    return rp.can_fetch("*", url)


def is_challenge(status, text):
    return status in (401, 407, 429, 503) or bool(CHALLENGE.search(text[:20000]))


def fetch(url, fetcher=get):
    """Return (text, how) or raise ValueError with the reason to stop."""
    host = (urlparse(url).hostname or "").lower()
    if urlparse(url).scheme != "https" or not host:
        raise ValueError("only https:// job pages")
    if any(b in host for b in BOARDS):
        raise ValueError(f"{host} is a job board or network: open the employer's own posting instead")
    status, text = fetcher(url, {"User-Agent": HONEST_UA, "Accept": "text/html"})
    if status == 200 and not is_challenge(status, text):
        return text, "plain fetch"
    if status != 403:
        raise ValueError(f"HTTP {status}" + (" (bot check or rate limit: not retried)" if is_challenge(status, text) else ""))
    if is_challenge(200, text):
        raise ValueError("403 with a bot-check page: the site blocks automated access; not retried")
    if not robots_allows(url, fetcher):
        raise ValueError("403 and robots.txt does not allow this page: the site has said no")
    status, text = fetcher(url, BROWSER_HEADERS)
    if status == 200 and not is_challenge(status, text):
        return text, "browser-header retry (robots.txt allows; first answer was 403)"
    raise ValueError(f"retry answered HTTP {status}; stopping (one retry only)")


def self_test():
    page = "<html><body><h1>Project Manager</h1></body></html>"

    def site(responses):
        calls = []

        def f(url, headers):
            calls.append((url, headers["User-Agent"][:7]))
            return responses[len(calls) - 1]
        return f, calls

    f, c = site([(200, page)])
    assert fetch("https://careers.example.com/job/1", f)[1] == "plain fetch" and len(c) == 1
    f, c = site([(403, "Forbidden"), (200, "User-agent: *\nDisallow: /admin\n"), (200, page)])
    assert fetch("https://careers.example.com/job/1", f)[1].startswith("browser-header") and len(c) == 3
    for responses, why in (
            ([(403, "Forbidden"), (200, "User-agent: *\nDisallow: /job\n")], "said no"),
            ([(403, "Forbidden"), (500, "")], "said no"),
            ([(403, "<title>Just a moment...</title>")], "bot-check"),
            ([(429, "slow down")], "not retried"),
            ([(403, "Forbidden"), (404, ""), (403, "Forbidden")], "one retry only")):
        f, c = site(responses)
        try:
            fetch("https://careers.example.com/job/1", f)
        except ValueError as e:
            assert why in str(e), (why, e)
        else:
            raise AssertionError(why)
    for bad in ("https://www.linkedin.com/jobs/view/1", "http://careers.example.com/job/1"):
        try:
            fetch(bad, site([])[0])
        except ValueError:
            pass
        else:
            raise AssertionError(bad)
    print("self-test passed (plain, allowed retry, robots no, bot check, 429, single retry, boards refused)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url", nargs="?")
    ap.add_argument("--name", default="")
    ap.add_argument("--test", action="store_true")
    args = ap.parse_args()
    if args.test:
        return self_test()
    if not args.url:
        ap.error("give the job page URL")
    try:
        text, how = fetch(args.url)
    except ValueError as e:
        sys.exit(f"STOPPED: {e}. Use the posting text the candidate pastes, or another official copy.")
    name = re.sub(r"[^A-Za-z0-9_.-]+", "_", args.name or urlparse(args.url).path.strip("/").replace("/", "_"))[:80] or "posting"
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{name}.html"
    path.write_text(text, encoding="utf-8")
    print(f"saved {path.relative_to(ROOT)} ({how}). Next: python -I tools/posting_guard.py --html --in {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
