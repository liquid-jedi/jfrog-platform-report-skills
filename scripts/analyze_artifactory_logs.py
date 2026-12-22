#!/usr/bin/env python3
"""Normalize locally downloaded Artifactory access and request logs.

The parser emits aggregates only. It never copies IP addresses, tokens, request
headers, artifact paths, or raw log lines into report evidence.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


ACCESS = re.compile(
    r"^(?P<timestamp>\S+)\s+\[(?P<trace>[^]]*)]\s+"
    r"\[(?P<decision>ACCEPTED|DENIED)\s+(?P<action>[^]]+)]"
    r"(?:\s+(?P<repository>[^\s:]+):.*)?\s+for client\s*:\s*"
    r"(?P<username>.*?)\s+/\s+(?P<ip>\S+)(?:\s+\[(?P<auth>[^]]+)])?\s*$"
)


def parse_time(value: str) -> datetime:
    cleaned = value.strip().replace("Z", "+00:00")
    parsed = datetime.fromisoformat(cleaned)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def read_lines(path: Path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", errors="replace") as handle:
        yield from handle


def parse_access(line: str) -> dict | None:
    match = ACCESS.match(line.strip())
    if not match:
        return None
    value = match.groupdict()
    try:
        value["timestamp"] = parse_time(value["timestamp"])
    except ValueError:
        return None
    value["action"] = value["action"].strip().upper()
    value["username"] = value["username"].strip()
    return value


def parse_request(line: str) -> dict | None:
    parts = line.rstrip("\n").split("|", 10)
    if len(parts) < 10:
        return None
    try:
        timestamp = parse_time(parts[0])
        status = int(parts[6])
        duration = float(parts[9])
    except (ValueError, TypeError):
        return None
    return {
        "timestamp": timestamp,
        "username": parts[3].strip(),
        "method": parts[4].strip().upper(),
        "status": status,
        "duration_ms": duration,
        "user_agent": parts[10].strip() if len(parts) > 10 else "",
    }


def percentile(values: list[float], percentile_value: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    rank = max(0, math.ceil(percentile_value * len(ordered)) - 1)
    return round(ordered[rank], 2)


def in_period(timestamp: datetime, start: datetime, end: datetime) -> bool:
    return start <= timestamp <= end


def identity_allowed(value: str) -> bool:
    return bool(value and value.lower() not in {"anonymous", "na", "n/a", "unknown"})


def input_preflight(paths: list[Path], start: datetime, end: datetime,
                    file_threshold: int, total_threshold: int) -> dict:
    files = [{"path": str(path), "bytes": path.stat().st_size} for path in paths]
    total = sum(item["bytes"] for item in files)
    large = total > total_threshold or any(item["bytes"] > file_threshold for item in files)
    identity = {
        "files": files,
        "date_from": start.isoformat().replace("+00:00", "Z"),
        "date_to": end.isoformat().replace("+00:00", "Z"),
    }
    fingerprint = hashlib.sha256(
        json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()[:16]
    return {
        **identity, "total_bytes": total, "large_collection": large,
        "fingerprint": fingerprint, "file_threshold": file_threshold,
        "total_threshold": total_threshold,
    }


def analyze(access_paths: list[Path], request_paths: list[Path], start: datetime, end: datetime) -> dict:
    timestamps: list[datetime] = []
    access_rows: list[dict] = []
    request_rows: list[dict] = []
    diagnostics = {"access_lines": 0, "access_parsed": 0, "request_lines": 0, "request_parsed": 0}

    for path in access_paths:
        for line in read_lines(path):
            diagnostics["access_lines"] += 1
            row = parse_access(line)
            if not row:
                continue
            diagnostics["access_parsed"] += 1
            timestamps.append(row["timestamp"])
            if in_period(row["timestamp"], start, end):
                access_rows.append(row)

    for path in request_paths:
        for line in read_lines(path):
            diagnostics["request_lines"] += 1
            row = parse_request(line)
            if not row:
                continue
            diagnostics["request_parsed"] += 1
            timestamps.append(row["timestamp"])
            if in_period(row["timestamp"], start, end):
                request_rows.append(row)

    earliest = min(timestamps) if timestamps else None
    latest = max(timestamps) if timestamps else None
    boundary_covered = bool(earliest and latest and earliest <= start and latest >= end)
    access_identities = Counter(row["username"] for row in access_rows if identity_allowed(row["username"]))
    request_identities = Counter(row["username"] for row in request_rows if identity_allowed(row["username"]))
    identities = set(access_identities) | set(request_identities)
    actions = Counter(row["action"] for row in access_rows)
    repositories = Counter(row["repository"] for row in access_rows if row.get("repository"))
    denied = sum(row["decision"] == "DENIED" for row in access_rows)
    statuses = Counter(str(row["status"] // 100) + "xx" for row in request_rows)
    methods = Counter(row["method"] for row in request_rows)
    durations = [row["duration_ms"] for row in request_rows]

    return {
        "schema_version": "1.0",
        "status": "available" if boundary_covered else ("partial" if timestamps else "no_data"),
        "complete": boundary_covered,
        "classification": "observed",
        "source": "Locally supplied Artifactory access/request logs",
        "period": {
            "date_from": start.isoformat().replace("+00:00", "Z"),
            "date_to": end.isoformat().replace("+00:00", "Z"),
        },
        "coverage": {
            "earliest_record": earliest.isoformat().replace("+00:00", "Z") if earliest else None,
            "latest_record": latest.isoformat().replace("+00:00", "Z") if latest else None,
            "period_boundaries_covered": boundary_covered,
            "note": ("The supplied files span both report-period boundaries."
                     if boundary_covered else
                     "The supplied files do not span both report-period boundaries; aggregates are partial and must not be presented as a complete week."),
        },
        "metrics": {
            "active_authenticated_identities": len(identities),
            "access_events": len(access_rows),
            "denied_access_events": denied,
            "request_events": len(request_rows),
            "http_error_responses": statuses.get("4xx", 0) + statuses.get("5xx", 0),
            "request_duration_p95_ms": percentile(durations, 0.95),
        },
        "top_identities": Counter({name: access_identities[name] + request_identities[name] for name in identities}).most_common(10),
        "top_repositories": repositories.most_common(10),
        "access_actions": actions.most_common(),
        "request_methods": methods.most_common(),
        "response_status_families": statuses.most_common(),
        "diagnostics": diagnostics,
        "privacy": "IP addresses, tokens, request headers, artifact paths and raw log lines are not copied into normalized evidence.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Analyze locally downloaded Artifactory logs")
    parser.add_argument("--access-log", action="append", default=[], type=Path)
    parser.add_argument("--request-log", action="append", default=[], type=Path)
    parser.add_argument("--date-from", required=True)
    parser.add_argument("--date-to", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--large-input-ack")
    parser.add_argument("--large-file-threshold", type=int, default=1024 ** 3)
    parser.add_argument("--large-total-threshold", type=int, default=2 * 1024 ** 3)
    args = parser.parse_args()
    if not args.access_log and not args.request_log:
        parser.error("at least one --access-log or --request-log is required")
    missing = [str(path) for path in args.access_log + args.request_log if not path.is_file()]
    if missing:
        parser.error("log file not found: " + ", ".join(missing))
    start, end = parse_time(args.date_from), parse_time(args.date_to)
    if end < start:
        parser.error("date-to precedes date-from")
    preflight = input_preflight(args.access_log + args.request_log, start, end,
                                args.large_file_threshold, args.large_total_threshold)
    if preflight["large_collection"] and args.large_input_ack != preflight["fingerprint"]:
        print(json.dumps({
            "status": "acknowledgement_required",
            "message": "Large local Artifactory log collection detected; parsing has not started.",
            "preflight": preflight,
            "caveats": [
                "Parsing time and memory use depend on line count and compression ratio, not only file size.",
                "Period-matched rows are retained in memory for exact aggregation and can exceed input size.",
                "Raw log lines are not inserted into agent context, so file size does not provide an agent-token estimate.",
            ],
            "resume": f"--large-input-ack {preflight['fingerprint']}",
        }, indent=2))
        return 20
    payload = analyze(args.access_log, args.request_log, start, end)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
