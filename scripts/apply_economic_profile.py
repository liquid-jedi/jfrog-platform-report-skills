#!/usr/bin/env python3
"""Attach optional external benchmark context to normalized report JSON."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from economic_profile import build


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--server", required=True)
    parser.add_argument("--benchmark", required=True, type=Path)
    parser.add_argument("--profile-snapshot", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    benchmark = json.loads(args.benchmark.read_text(encoding="utf-8"))
    economic, profile, resolved_path = build(args.server, benchmark, None)
    report["economic_model"] = economic
    for note in report.get("availability_notes", []):
        if note.get("area") != "Economic context":
            continue
        note.update({"status": "Effectiveness available; ROI optional",
                     "current_state": "Platform effectiveness uses classified JFrog metrics. Financial ROI is not requested from the report operator.",
                     "next_step": "Use the default effectiveness view; optionally add an approved value profile or the separate external benchmark appendix."})
    report.setdefault("provenance", {})["economic_profile"] = {
        "resolved_path": str(resolved_path), "configured": profile is not None,
        "status": (profile or {}).get("status", "not_configured"),
        "classification": economic["classification"],
    }
    snapshot = {"schema_version": "1.0", "server_id": args.server,
                "status": (profile or {}).get("status", "not_configured"),
                "mode": (profile or {}).get("mode", "platform_effectiveness"),
                "profile_id": (profile or {}).get("profile_id"),
                "profile_path": str(resolved_path),
                "classification": economic["classification"],
                "benchmark_id": benchmark["id"]}
    args.profile_snapshot.write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8")
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
