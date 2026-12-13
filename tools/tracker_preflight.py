"""Read-only comparison of proposed and freshly read tracker snapshots."""
import json
import sys


def matches(expected, current):
    for row in (expected, current):
        if not isinstance(row, dict):
            return False
        for key in ("job_id", "employer", "role"):
            if not isinstance(row.get(key), str) or not row[key].strip():
                return False
        if not isinstance(row.get("requisition"), str):
            return False
        if not isinstance(row.get("values"), dict) or not row["values"]:
            return False
    return json.dumps(expected, sort_keys=True) == json.dumps(current, sort_keys=True)


if __name__ == "__main__":
    try:
        data = json.load(sys.stdin)
        ok = isinstance(data, dict) and matches(data.get("expected"), data.get("current"))
    except (ValueError, OSError):
        ok = False
    print("Snapshot matches" if ok else "Hold tracker update")
    sys.exit(0 if ok else 1)
