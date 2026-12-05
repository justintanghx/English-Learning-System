#!/usr/bin/env python3
"""Reproduce the offline, data-only Gemini timezone bundle from tzdata 2026.6.

Maintainer tool only. Runtime recovery reads the committed JSON and never needs
to install this distribution or contact a package index.
"""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import importlib.metadata
import io
import json
from pathlib import Path, PurePosixPath
from zoneinfo import ZoneInfo


VERSION = "2026.6"
IANA_VERSION = "2026f"


def build_bundle() -> bytes:
    distribution = importlib.metadata.distribution("tzdata")
    if distribution.version != VERSION:
        raise ValueError(f"Expected tzdata {VERSION}; found {distribution.version}")
    import tzdata
    if tzdata.IANA_VERSION != IANA_VERSION:
        raise ValueError("Unexpected IANA data version")
    records = {
        row[0]: row[1:] for row in csv.reader(io.StringIO(distribution.read_text("RECORD") or ""))
    }

    def read_checked(relative: str) -> bytes:
        path = Path(distribution.locate_file(relative))
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Expected regular distribution file: {relative}")
        raw = path.read_bytes()
        checksum, size = records.get(relative, ("", ""))
        expected = "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).decode("ascii").rstrip("=")
        if checksum != expected or size != str(len(raw)):
            raise ValueError(f"Distribution RECORD mismatch: {relative}")
        return raw

    zones = {}
    licenses = []
    for item in sorted(distribution.files or [], key=str):
        relative = str(item).replace("\\", "/")
        if relative.startswith("tzdata/zoneinfo/"):
            if "__pycache__" in PurePosixPath(relative).parts or PurePosixPath(relative).suffix in {".py", ".pyc"}:
                continue
            raw = read_checked(relative)
            if not raw.startswith(b"TZif"):
                continue
            name = relative.removeprefix("tzdata/zoneinfo/")
            parts = PurePosixPath(name).parts
            if not parts or any(part in {"", ".", ".."} for part in parts):
                raise ValueError(f"Unsafe timezone name: {name}")
            ZoneInfo.from_file(io.BytesIO(raw), key=name)
            zones[name] = {
                "sha256": hashlib.sha256(raw).hexdigest(),
                "data_base64": base64.b64encode(raw).decode("ascii"),
            }
        elif ".dist-info/licenses/" in relative and "LICENSE" in PurePosixPath(relative).name:
            licenses.append({"name": relative.split(".dist-info/", 1)[1], "text": read_checked(relative).decode("utf-8")})
    if len(zones) != 598 or not {"UTC", "Asia/Shanghai", "America/New_York"} <= zones.keys() or len(licenses) != 2:
        raise ValueError("Incomplete pinned timezone distribution")
    document = {
        "schema": 1,
        "distribution": "tzdata",
        "version": VERSION,
        "iana_version": IANA_VERSION,
        "source_url": f"https://pypi.org/project/tzdata/{VERSION}/",
        "provenance": "Data and licenses copied from the installed distribution and checked against its SHA-256 RECORD; no Python package code is bundled.",
        "licenses": licenses,
        "zones": zones,
    }
    return (json.dumps(document, ensure_ascii=True, indent=2, sort_keys=True) + "\n").encode("utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "gemini_assets/timezone-data.json")
    parser.add_argument("--check", action="store_true", help="Compare with an existing committed bundle without writing")
    args = parser.parse_args()
    raw = build_bundle()
    if args.check:
        if args.out.read_bytes() != raw:
            raise ValueError("Committed timezone bundle differs from the pinned distribution")
        action = "verified"
    else:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("xb") as stream:
            stream.write(raw)
        action = "created"
    print(json.dumps({"status": action, "path": str(args.out), "version": VERSION, "iana_version": IANA_VERSION,
                      "zones": 598, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, importlib.metadata.PackageNotFoundError) as exc:
        raise SystemExit(str(exc))
