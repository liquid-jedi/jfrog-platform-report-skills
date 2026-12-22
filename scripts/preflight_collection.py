#!/usr/bin/env python3
"""Estimate live collection scale before a weekly report downloads full evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode


def canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def api(server: str, path: str, *, body: dict | None = None) -> tuple[object, float, int]:
    command = ["jf", "api", "--server-id", server, path, "--timeout", "180"]
    input_path = None
    if body is not None:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(body, handle, separators=(",", ":"))
            input_path = Path(handle.name)
        command += ["-X", "POST", "-H", "Content-Type: application/json", "--input", str(input_path)]
    started = time.monotonic()
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=195)
    finally:
        if input_path:
            input_path.unlink(missing_ok=True)
    elapsed = time.monotonic() - started
    if result.returncode:
        raise RuntimeError(f"preflight failed for {path}: {(result.stderr or result.stdout).strip()}")
    payload = json.loads(result.stdout or "null")
    return payload, elapsed, len(canonical(payload))


def windows(date_from: str, date_to: str) -> list[tuple[str, str]]:
    parse = lambda value: datetime.fromisoformat(value.replace("Z", "+00:00"))
    fmt = lambda value: value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    start, end = parse(date_from), parse(date_to)
    result = []
    cursor = start
    while cursor <= end:
        right = min(cursor + timedelta(hours=168) - timedelta(seconds=1), end)
        result.append((fmt(cursor), fmt(right)))
        cursor = right + timedelta(seconds=1)
    return result


def estimate(total: int, page_size: int, sample_rows: int, sample_bytes: int,
             threshold: int, identifier: str, label: str) -> dict:
    pages = math.ceil(total / page_size) if total else 0
    bytes_per_row = sample_bytes / sample_rows if sample_rows else None
    raw_bytes = round(bytes_per_row * total) if bytes_per_row is not None else None
    return {
        "id": identifier, "label": label, "total_rows": total, "page_size": page_size,
        "estimated_pages": pages, "estimated_raw_bytes": raw_bytes,
        "large": total > threshold, "row_threshold": threshold,
    }


def assess(workloads: list[dict], *, page_threshold: int, raw_bytes_threshold: int,
           context: dict) -> dict:
    for item in workloads:
        reasons = []
        if item.get("large"):
            reasons.append(f"rows exceed {item['row_threshold']:,}")
        if item.get("estimated_pages", 0) > page_threshold:
            reasons.append(f"API pages exceed {page_threshold:,}")
        if (item.get("estimated_raw_bytes") or 0) > raw_bytes_threshold:
            reasons.append(f"estimated raw evidence exceeds {raw_bytes_threshold / 1024 ** 3:.1f} GiB")
        item["large"] = bool(reasons)
        item["risk_reasons"] = reasons
    total_pages = sum(item.get("estimated_pages", 0) for item in workloads)
    raw_bytes = sum(item.get("estimated_raw_bytes") or 0 for item in workloads)
    identity = {**context, "workloads": [{key: item.get(key) for key in
                ("id", "total_rows", "page_size", "estimated_pages")} for item in workloads]}
    fingerprint = hashlib.sha256(canonical(identity)).hexdigest()[:16]
    large = any(item["large"] for item in workloads)
    return {
        "schema_version": "1.0", **context, "status": "acknowledgement_required" if large else "ready",
        "large_collection": large, "fingerprint": fingerprint, "workloads": workloads,
        "estimate": {
            "api_requests": total_pages,
            "elapsed_minutes_low": round(total_pages / 4 / 60, 1),
            "elapsed_minutes_high": round(total_pages / 1 / 60, 1),
            "raw_storage_bytes": raw_bytes,
            "peak_memory_bytes_low": raw_bytes * 2 if raw_bytes else None,
            "peak_memory_bytes_high": raw_bytes * 4 if raw_bytes else None,
            "basis": "Rough planning range of 1 to 4 completed page requests per second; not an SLA.",
        },
        "caveats": [
            "A full collection can place sustained read load on JFrog and consume substantial network, disk and memory.",
            "The run is atomic: partial pagination is preserved for diagnostics but is never promoted as a report.",
            "Agent token usage is not proportional to event rows because raw pages remain on disk and are not placed in the model context. Exact token usage cannot be predicted in advance.",
            "Stopping the process preserves the failed run only after collection begins; a later run starts fresh unless a collector explicitly supports checkpoints.",
        ],
    }


def collect_plan(args) -> dict:
    workloads = []
    curation_total = curation_bytes = curation_rows = 0
    for start, end in windows(args.date_from, args.date_to):
        query = urlencode({"order_by": "id", "direction": "desc", "num_of_rows": 100,
                           "created_at_start": start, "created_at_end": end,
                           "include_total": "true", "dry_run": "false"}, safe=":")
        payload, _elapsed, size = api(args.server, f"/xray/api/v1/curation/audit/packages?{query}")
        curation_total += int((payload.get("meta") or {}).get("total_count") or 0)
        curation_rows += len(payload.get("data") or [])
        curation_bytes += size
    workloads.append(estimate(curation_total, 2000, curation_rows, curation_bytes,
                              args.curation_threshold, "curation-audit", "Curation audit events"))

    xray, _elapsed, size = api(args.server, "/xray/api/v1/violations", body={
        "filters": {"created_from": args.date_from, "created_until": args.date_to},
        "pagination": {"limit": 100, "offset": 1, "order_by": "severity", "direction": "desc"},
    })
    workloads.append(estimate(int(xray.get("total_violations") or 0), 500,
                              len(xray.get("violations") or []), size,
                              args.xray_threshold, "xray-violations", "Xray violation occurrences"))

    repositories, _elapsed, size = api(args.server, "/artifactory/api/repositories")
    repository_rows = repositories if isinstance(repositories, list) else []
    workloads.append(estimate(len(repository_rows), max(1, len(repository_rows)), len(repository_rows), size,
                              args.repository_threshold, "artifactory-repositories", "Artifactory repositories"))

    tokens, _elapsed, size = api(args.server, "/access/api/v1/tokens")
    token_rows = tokens.get("tokens", []) if isinstance(tokens, dict) else []
    workloads.append(estimate(len(token_rows), max(1, len(token_rows)), len(token_rows), size,
                              args.token_threshold, "access-tokens", "Active Access tokens"))
    return assess(workloads, page_threshold=args.page_threshold,
                  raw_bytes_threshold=args.raw_bytes_threshold,
                  context={"server_id": args.server, "date_from": args.date_from, "date_to": args.date_to})


def main() -> int:
    parser = argparse.ArgumentParser(description="Estimate weekly JFrog report collection volume")
    parser.add_argument("--server", required=True); parser.add_argument("--date-from", required=True); parser.add_argument("--date-to", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--curation-threshold", type=int, default=250_000)
    parser.add_argument("--xray-threshold", type=int, default=250_000)
    parser.add_argument("--repository-threshold", type=int, default=5_000)
    parser.add_argument("--token-threshold", type=int, default=10_000)
    parser.add_argument("--page-threshold", type=int, default=500)
    parser.add_argument("--raw-bytes-threshold", type=int, default=1024 ** 3)
    args = parser.parse_args()
    plan = collect_plan(args)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
