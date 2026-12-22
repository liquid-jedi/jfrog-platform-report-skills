#!/usr/bin/env python3
"""Attach the external TEI benchmark without applying customer financial profiles."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--benchmark", required=True, type=Path)
    parser.add_argument("--snapshot", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    source = json.loads(args.benchmark.read_text(encoding="utf-8"))
    benchmark = {
        "status": "benchmark", "classification": "benchmark", "currency": "USD",
        "title": source["title"],
        "source": {"id": source["id"], "publisher": source["publisher"],
                   "study_context": source["study_context"]},
        "summary": source["three_year_risk_adjusted"],
        "benefit_categories": source["benefit_categories_pv_usd"],
        "composite": source["composite"],
        "methodology_inputs": source.get("projection_defaults", {}),
        "disclaimer": source["applicability_note"],
    }
    model = report.get("economic_model") or {
        "status": "effectiveness", "classification": "derived", "currency": None,
        "summary": {}, "scenarios": {}, "assumptions": [], "unavailable_models": [],
    }
    model["external_benchmark"] = benchmark
    report["economic_model"] = model
    report.setdefault("provenance", {})["external_benchmark"] = {
        "id": source["id"], "classification": "benchmark", "applied_to_customer_roi": False,
    }
    snapshot = {"schema_version": "1.0", "benchmark_id": source["id"],
                "classification": "benchmark", "applied_to_customer_roi": False}
    args.snapshot.write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8")
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
