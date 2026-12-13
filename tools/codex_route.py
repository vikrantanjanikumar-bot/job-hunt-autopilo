"""Compact, local routing for one discover.py descriptions file."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import screen_jobs


def route(jobs):
    preferred = screen_jobs.preferred_locations()
    floor = screen_jobs.min_lpa_threshold()
    result = []
    for index, job in enumerate(jobs):
        rating, notes = screen_jobs.rate(job, preferred, floor)
        review = str(job.get("review") or job.get("tracker_check") or "").lower()
        if not (job.get("direct_url") or job.get("url")):
            queue = "missing_link"
        elif job.get("tracker_check") or "review " in review or "possible repost" in review:
            queue = "duplicate_review"
        elif rating < 50:
            queue = "screen_review"
        elif len((job.get("description") or "").strip()) < 200:
            queue = "needs_evidence"
        else:
            queue = "verify"
        result.append(dict(row=index, queue=queue, screen=rating, notes=notes,
                           company=job.get("company"), title=job.get("title"),
                           location=job.get("location"), posted=job.get("posted"),
                           needs_text=len((job.get("description") or "").strip()) < 200))
    return sorted(result, key=lambda x: (screen_jobs.PREFERRED_LABEL not in x["notes"], -x["screen"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--row", type=int, help="Read one zero-based source record for verification")
    args = parser.parse_args()
    raw = args.source.read_bytes()
    jobs = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(jobs, list) or not all(isinstance(x, dict) for x in jobs):
        parser.error("Expected a JSON list of job records")
    digest = hashlib.sha256(raw).hexdigest()
    folder = ROOT / "codex_runs" / "routing"
    target = folder / (args.source.stem + "_" + digest[:12] + ".json")
    if args.row is not None:
        if not target.exists() or not 0 <= args.row < len(jobs):
            parser.error("Missing current queue or invalid row. Route the current file first.")
        print(json.dumps(jobs[args.row]))
        return
    rows = route(jobs)
    folder.mkdir(exist_ok=True, parents=True)
    target.write_text(json.dumps(dict(source=args.source.name, sha256=digest, rows=rows),
                                 ensure_ascii=False, indent=1), encoding="utf8")
    print(json.dumps(dict(file=str(target.relative_to(ROOT)), total=len(rows),
                          queues=Counter(r["queue"] for r in rows), empty=not rows)))


if __name__ == "__main__":
    main()
