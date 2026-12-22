"""Validate the scoring bot's CSV before queue handoff."""
import argparse
import csv

FIELDS = "n employer title location url posted fit decision variant lane blockers gaps why".split()
VARIANTS = {"Project_Controls_Planning", "Programme_NPI_Management", "Defence_Export_Programmes"}


def validate(rows):
    errors = []
    for row in rows:
        label = row.get("n") or "unknown"
        if not (row.get("why") or "").strip():
            errors.append(f"{label}: missing reason")
        if row.get("decision", "").lower() not in {"apply", "skip", "hold", "recheck"}:
            errors.append(f"{label}: invalid decision")
        try:
            if not 0 <= int(row.get("fit", "")) <= 100:
                raise ValueError()
        except (TypeError, ValueError):
            errors.append(f"{label}: invalid fit")
        variant = row.get("variant") or ""
        if (variant and variant not in VARIANTS) or (row.get("decision") == "apply" and not variant):
            errors.append(f"{label}: invalid or missing variant")
    return errors


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("csv")
    args = parser.parse_args()
    with open(args.csv, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not set(FIELDS).issubset(reader.fieldnames or []):
            print("Missing required columns")
            return 2
        errors = validate(reader)
    for error in errors:
        print(error)
    print(f"{len(errors)} scoring errors")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
