"""Read-only local setup checks. Does not connect accounts or print config values."""
import argparse
import importlib.util
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FEATURES = {
    "discovery": {"modules": ("requests", "bs4"), "files": ("tools/hunter.py", "tools/discover.py", "tools/hunt_all.py")},
    "documents": {"modules": ("reportlab", "pypdf"), "files": ("tools/resume.py", "tools/tailor_resume.py", "tools/cover_letter.py")},
    "feeds": {"modules": (), "files": ("tools/ats_watch.py",)},
    "jobspy": {"modules": ("jobspy",), "files": ("tools/discover.py",)},
    "gmail": {"modules": ("googleapiclient", "google_auth_oauthlib"), "files": ("tools/alert_import.py",)},
    "browser": {"modules": (), "files": ()},
}
DEFAULT = ("discovery", "documents")
CONFIGS = ("resume_content", "form_facts", "discover_config")

def check(root, features=DEFAULT, mode="setup", module_check=None, which=None):
    root = Path(root)
    module_check = module_check or (lambda name: importlib.util.find_spec(name) is not None)
    which = which or shutil.which
    rows = []
    def add(name, status, detail):
        rows.append({"name": name, "status": status, "detail": detail})
    add("python", "ok" if sys.version_info >= (3, 10) else "missing", "Python 3.10 or newer")
    seen = set()
    for feature in dict.fromkeys(features):
        if feature not in FEATURES:
            add(feature, "missing", "Unknown feature")
            continue
        spec = FEATURES[feature]
        for mod in spec["modules"]:
            if mod not in seen:
                try:
                    present = module_check(mod)
                except (ImportError, ModuleNotFoundError, ValueError):
                    present = False
                add("module " + mod, "ok" if present else "missing", "Required for " + feature)
                seen.add(mod)
        for file in spec["files"]:
            if file not in seen:
                add(file, "ok" if (root / file).is_file() else "missing", feature)
                seen.add(file)
        if feature == "browser":
            for exe in ("node", "npx"):
                add(exe, "ok" if which(exe) else "check", "For a Node-based browser MCP, if selected")
            add("browser connection", "check", "Verify the agent can list tabs and upload a test file in its approved folder")
        if feature == "gmail":
            add("Gmail authorization", "check", "Verify read-only access separately; no credentials are inspected")
    for name in CONFIGS:
        actual = root / "tools" / (name + ".json")
        example = root / "tools" / (name + ".example.json")
        path = actual if actual.is_file() or mode == "live" else example
        if not path.is_file():
            add(name, "missing", "Create private configuration during onboarding" if mode == "live" else "Missing example template")
            continue
        try:
            value = json.loads(path.read_text(encoding="utf-8-sig"))
            valid = isinstance(value, dict) and bool(value)
        except (OSError, ValueError):
            valid = False
        add(name, "ok" if valid else "missing", "JSON structure only; verify facts and placeholders separately")
    return rows

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("setup", "live"), default="setup")
    parser.add_argument("--feature", action="append", choices=tuple(FEATURES), help="Repeat to select features; default discovery and documents")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    rows = check(ROOT, args.feature or DEFAULT, args.mode)
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        for row in rows:
            print("{:7} {} - {}".format(row["status"].upper(), row["name"], row["detail"]))
        print("Local checks only. Verify connected tools and candidate facts separately.")
    return int(any(row["status"] == "missing" for row in rows))

if __name__ == "__main__":
    sys.exit(main())
