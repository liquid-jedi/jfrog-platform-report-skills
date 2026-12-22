#!/usr/bin/env python3
"""Attach normalized local Artifactory log evidence to a report."""

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--log-evidence", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    evidence = json.loads(args.log_evidence.read_text(encoding="utf-8"))
    art = report.setdefault("artifactory_detail", {"status": "partial", "metrics": []})
    art["local_log_evidence"] = evidence
    metrics = evidence.get("metrics") or {}
    removed = {"artifactory-active-identities", "artifactory-access-events", "artifactory-denied-events"}
    art["metrics"] = [row for row in art.get("metrics") or [] if row.get("id") not in removed]
    classification = "observed"
    source = evidence.get("source") or "Local Artifactory logs"
    for metric_id, label, key, unit in [
        ("artifactory-active-identities", "Active authenticated identities", "active_authenticated_identities", "identities"),
        ("artifactory-access-events", "Artifactory access events", "access_events", "events"),
        ("artifactory-denied-events", "Denied Artifactory access events", "denied_access_events", "events"),
    ]:
        art["metrics"].append({
            "id": metric_id, "label": label, "value": metrics.get(key), "unit": unit,
            "classification": classification, "source": source, "formula": f"count({key})",
            "confidence": "high" if evidence.get("complete") else "low",
            "data_gaps": [] if evidence.get("complete") else [evidence.get("coverage", {}).get("note")],
        })
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
