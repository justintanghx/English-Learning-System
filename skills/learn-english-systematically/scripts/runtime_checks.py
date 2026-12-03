#!/usr/bin/env python3
"""Read-only checks for the IANA time-zone data used by the learning tools.

``check_timezone(name)`` returns a JSON-safe object whose ``status`` is ``ok``,
``invalid`` or ``missing_data``.  A missing database is an environment problem,
not evidence that an otherwise well-formed learner time zone is invalid.  This
module never installs packages or changes a learner record or system setting.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import platform
import re
from typing import Any

try:
    import zoneinfo
except ImportError:  # Report the runtime limitation instead of crashing at import.
    zoneinfo = None


def _tzdata_installed() -> bool:
    try:
        return importlib.util.find_spec("tzdata") is not None
    except (ImportError, AttributeError, ValueError):
        return False


def _well_formed_key(name: Any) -> bool:
    if not isinstance(name, str) or not name:
        return False
    # IANA keys are relative POSIX-style paths.  Reject path traversal, empty
    # components and malformed input before probing data availability.
    return all(
        part not in {"", ".", ".."}
        and re.fullmatch(r"[A-Za-z0-9._+-]+", part) is not None
        for part in name.split("/")
    )


def _available_keys() -> set[str]:
    try:
        return set(zoneinfo.available_timezones()) if zoneinfo is not None else set()
    except (OSError, ImportError, ValueError):
        return set()


def check_timezone(name: Any) -> dict[str, Any]:
    """Check a zone using the current runtime without mutating global TZPATH.

    A key absent from an available database is reported as unrecognized by that
    installed database.  When no database can be inspected, a well-formed key
    remains unverified (``missing_data``), including a possibly misspelled key.
    ``no_cache`` prevents an earlier successful lookup from masking later loss
    of the backing database during a runtime check.
    """
    result = {
        "status": "invalid",
        "timezone": name if isinstance(name, str) else None,
        "message": "",
        "reason": "invalid_timezone_key",
        "zoneinfo_available": zoneinfo is not None,
        "iana_data_available": False,
        "tzdata_installed": _tzdata_installed(),
        "platform": platform.system(),
        "recommendation": None,
    }
    if not _well_formed_key(name):
        result["message"] = (
            "Time zone must be a nonempty IANA identifier such as Asia/Shanghai; "
            "absolute paths, empty path components and traversal are invalid."
        )
        return result
    if zoneinfo is None:
        result.update(
            status="missing_data",
            reason="zoneinfo_unavailable",
            message="This Python runtime has no zoneinfo module; the time zone could not be verified.",
            recommendation="Use a supported Python runtime with zoneinfo and install tzdata if IANA data is absent.",
        )
        return result
    try:
        zoneinfo.ZoneInfo.no_cache(name)
    except zoneinfo.ZoneInfoNotFoundError:
        available = _available_keys()
        if available and name not in available:
            result.update(
                reason="unknown_timezone",
                iana_data_available=True,
                message=f"Time zone {name!r} is not recognized by the installed IANA time-zone data.",
                recommendation="Check the identifier against the learner's intended time zone; retain the original record until corrected.",
            )
            return result
        result.update(
            status="missing_data",
            reason="iana_data_unavailable",
            message=(
                f"IANA data for {name!r} could not be loaded; the time zone remains unverified. "
                "This is not a determination that the learner's time zone is invalid."
            ),
            recommendation=(
                "Install or repair IANA data in this Python environment, commonly with "
                "python -m pip install tzdata, then retry. No package or system setting was changed."
            ),
        )
        return result
    except (OSError, ValueError) as exc:
        result.update(
            status="missing_data",
            reason="iana_data_unreadable",
            message=f"Time-zone data for {name!r} is unavailable or unreadable ({type(exc).__name__}).",
            recommendation="Repair this Python environment's IANA time-zone data, then retry; keep the learner record unchanged.",
        )
        return result
    result.update(
        status="ok",
        reason="timezone_resolved",
        iana_data_available=True,
        message=f"Time zone {name!r} resolves successfully in this Python runtime.",
    )
    if result["platform"] == "Windows" and not result["tzdata_installed"]:
        result["recommendation"] = (
            "IANA data is available now. For a portable Windows installation, include "
            "the tzdata package in this Python environment; Windows does not normally "
            "provide an IANA database for Python. No installation was performed."
        )
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timezone", default="UTC", help="IANA time zone to verify")
    args = parser.parse_args(argv)
    result = check_timezone(args.timezone)
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return {"ok": 0, "invalid": 2, "missing_data": 3}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
