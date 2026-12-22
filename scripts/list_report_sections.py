#!/usr/bin/env python3
"""Print the portable report-section selection contract for any agent host."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


CATALOG = Path(__file__).resolve().parent.parent / "assets" / "report-sections.json"


USABLE = {"available", "partial", "feature_detect_during_collection", "no_data"}


def selection(catalog: dict, requested: str | None, capabilities: dict | None = None) -> dict:
    known = [row["id"] for row in catalog["sections"]]
    capabilities = (capabilities or {}).get("capabilities", capabilities or {})
    available = []
    omitted = []
    for row in catalog["sections"]:
        capability = row.get("capability")
        status = (capabilities.get(capability) or capabilities.get(row["id"]) or {}).get("status") if capability else None
        if row.get("always_available") or not capabilities or status in USABLE:
            available.append(row["id"])
        else:
            omitted.append({"id": row["id"], "label": row["label"], "status": status or "not_detected"})
    choice = (requested or "full").strip().lower()
    if choice in {"all", "full"}:
        profile = "full"
        # Runtime has no collector today, but a Full report keeps its explicit
        # unavailable section so readers understand the coverage boundary.
        selected = [item for item in catalog["profiles"]["full"]
                    if item in available or item == "runtime"]
    elif choice == "executive":
        profile = "executive"
        selected = catalog["profiles"]["executive"]
    else:
        profile = "custom"
        selected = [part.strip() for part in choice.split(",") if part.strip()]
    unknown = sorted(set(selected) - set(known))
    if unknown:
        raise ValueError(f"unknown report sections: {', '.join(unknown)}")
    # A Full report may retain Runtime as an explicit unavailable coverage
    # statement. Custom selections still reject unsupported capabilities.
    allowed_unavailable = {"runtime"} if profile == "full" else set()
    unavailable = sorted(set(selected) - set(available) - allowed_unavailable)
    if unavailable:
        raise ValueError(f"selected sections are not available on this instance: {', '.join(unavailable)}")
    return {
        "schema_version": "1.0",
        "selection_required": False,
        "default": "full",
        "profile": profile,
        "show_section_list": profile == "custom",
        "profiles": catalog["profiles"],
        "sections": [row for row in catalog["sections"] if row["id"] in available],
        "omitted_capabilities": omitted,
        "selected": selected,
        "renderer_modules": ",".join(selected),
        "prompt": "Report: Full (recommended). Reply Proceed to continue, Executive for a concise leadership view, or Custom to choose individual sections."
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="List and validate modular JFrog report sections")
    parser.add_argument("--select", help="Full, Executive, or comma-separated custom section IDs")
    parser.add_argument("--capabilities", type=Path, help="Capability discovery JSON used to hide unavailable product sections")
    args = parser.parse_args()
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    try:
        capabilities = json.loads(args.capabilities.read_text(encoding="utf-8")) if args.capabilities else None
        result = selection(catalog, args.select, capabilities)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
