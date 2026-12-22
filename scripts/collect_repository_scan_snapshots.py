#!/usr/bin/env python3
"""Collect bounded Xray scan-status snapshots for selected repositories."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path


def select_repositories(report: dict, explicit: list[str], top: int) -> list[tuple[str, str]]:
    if explicit:
        return [(value, "user_selected") for value in dict.fromkeys(explicit)]
    rows = (report.get("xray") or {}).get("top_affected_repositories") or []
    selected = []
    for row in rows[:top]:
        name = row[0] if isinstance(row, list) else row.get("repository")
        if name:
            selected.append((str(name), "top_affected_repository"))
    return selected


def normalize_status(payload: dict) -> dict[str, int] | None:
    candidates = payload.get("items") or (payload.get("data") or {}).get("items") or payload.get("statuses") or []
    if not candidates:
        return None
    normalized = {"done": 0, "failed": 0, "pending": 0, "scanning": 0, "not_scanned": 0}
    for row in candidates:
        key = str(row.get("status") or row.get("status_name") or row.get("name") or "").strip().lower().replace(" ", "_")
        if key in normalized:
            normalized[key] += int(row.get("count") or row.get("value") or 0)
    return normalized


def safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", value)


def prior_snapshot(snapshot_root: Path, repository: str, period_key: str) -> dict | None:
    folder = snapshot_root / safe_name(repository)
    candidates = sorted(path for path in folder.glob("*.json") if path.stem < period_key)
    return json.loads(candidates[-1].read_text(encoding="utf-8")) if candidates else None


def comparison(current: dict | None, previous: dict | None) -> dict:
    if current is None:
        return {"status": "unavailable", "reason": "The repository status API returned no status items."}
    if not previous:
        return {"status": "unavailable", "reason": "No earlier weekly snapshot exists for this repository."}
    prior = previous.get("scan_status") or {}
    return {
        "status": "available",
        "classification": "derived",
        "formula": "current status inventory minus prior weekly status inventory",
        "delta": {key: current.get(key, 0) - int(prior.get(key, 0)) for key in current},
        "prior_period_key": previous.get("period_key"),
        "note": "Status-inventory deltas are not scan-execution counts.",
    }


def collect_one(server: str, repository: str) -> dict:
    path = "/xray/api/v1/metrics/repo/status?repo=" + urllib.parse.quote(repository, safe="")
    result = subprocess.run(
        ["jf", "api", "--server-id", server, path, "--timeout", "60"],
        check=True, capture_output=True, text=True,
    )
    payload = json.loads(result.stdout or "{}")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect Xray scan-status snapshots for selected repositories")
    parser.add_argument("--server-id", required=True)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--period-key", required=True)
    parser.add_argument("--snapshot-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--raw-dir", type=Path)
    parser.add_argument("--repository", action="append", default=[])
    parser.add_argument("--top", type=int, default=10)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    selected = select_repositories(report, args.repository, max(1, min(args.top, 25)))
    if not selected:
        raise SystemExit("No repositories selected. Supply --repository or a report with top_affected_repositories.")
    if args.dry_run:
        print(json.dumps({"server_id": args.server_id, "repositories": [name for name, _ in selected]}, indent=2))
        return 0

    collected_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    raw_dir = args.raw_dir or args.output.parent / "raw-repository-scans"
    raw_dir.mkdir(parents=True, exist_ok=True)
    snapshots = []
    failures = []
    for repository, reason in selected:
        try:
            raw_path = raw_dir / f"{safe_name(repository)}.json"
            if raw_path.is_file():
                payload = json.loads(raw_path.read_text(encoding="utf-8"))
            else:
                payload = collect_one(args.server_id, repository)
                raw_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
            status = normalize_status(payload)
            prior = prior_snapshot(args.snapshot_root, repository, args.period_key)
            snapshot = {
                "repository": repository,
                "period_key": args.period_key,
                "collected_at": collected_at,
                "selection_reason": reason,
                "classification": "observed" if status is not None else "unavailable",
                "source": "GET /xray/api/v1/metrics/repo/status",
                "scan_status": status,
                "comparison": comparison(status, prior),
            }
            folder = args.snapshot_root / safe_name(repository)
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"{args.period_key}.json").write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8")
            snapshots.append(snapshot)
        except (subprocess.CalledProcessError, json.JSONDecodeError) as error:
            failures.append({"repository": repository, "reason": str(error)})
        checkpoint = {
            "schema_version": "1.0", "server_id": args.server_id, "period_key": args.period_key,
            "collected_at": collected_at, "status": "partial" if failures else "available",
            "complete": len(snapshots) + len(failures) == len(selected),
            "snapshots": snapshots, "failures": failures,
            "interpretation": "Repository status snapshots describe current artifact inventory. Week-over-week deltas are not scan-execution counts.",
        }
        args.output.write_text(json.dumps(checkpoint, indent=2) + "\n", encoding="utf-8")
    print(args.output)
    return 0 if snapshots else 1


if __name__ == "__main__":
    raise SystemExit(main())
