#!/usr/bin/env python3
"""Combine reviewed aggregate source blocks; no network or data discovery."""
import argparse
import json
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--title", default="")
    parser.add_argument("--profile", type=Path)
    parser.add_argument("sources", type=Path, nargs="+")
    args = parser.parse_args()
    if not 1900 <= args.year <= 2200:
        parser.error("year out of range")
    report = {"year": args.year, "sources": []}
    if args.title:
        report["title"] = args.title
    try:
        for path in args.sources:
            with path.open(encoding="utf-8-sig") as file:
                source = json.load(file)
            if (not isinstance(source, dict) or
                not all(isinstance(source.get(k), str) and source[k].strip()
                        for k in ("label", "period", "coverage")) or
                not isinstance(source.get("metrics"), list)):
                raise ValueError("a source file does not match the aggregate schema")
            report["sources"].append({k: source[k] for k in
                ("label", "period", "coverage", "metrics", "series", "notes") if k in source})
        if args.profile:
            with args.profile.open(encoding="utf-8-sig") as file:
                profile = json.load(file)
            if not isinstance(profile, dict):
                raise ValueError("profile must be an object")
            report["profile"] = {k: profile[k] for k in
                ("headline", "summary", "strengths", "learning", "next") if k in profile}
        print(json.dumps(report, ensure_ascii=True, indent=2, allow_nan=False))
    except (OSError, ValueError):
        print("Could not read one of the files or validate its aggregate data.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
