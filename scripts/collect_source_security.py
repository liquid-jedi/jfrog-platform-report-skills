#!/usr/bin/env python3
"""Collect bounded, read-only Git repository scan evidence for one report period."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlencode

from collect_live import Collector


def parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def rows(payload: object, key: str) -> list[dict]:
    if not isinstance(payload, dict):
        return []
    value = payload.get(key)
    return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []


def stable_key(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:8]


def fetch_repositories(collector: Collector, page_size: int) -> tuple[list[dict], int]:
    collected: list[dict] = []
    page = 1
    total = 0
    while True:
        query = urlencode({"page": page, "limit": page_size,
                           "order_by": "last_scanned_date", "direction": "desc"})
        payload = collector.api(f"source-repositories-{page:04d}",
                                f"/xray/api/v1/git/repositories?{query}")
        batch = rows(payload, "repositories")
        total = int(payload.get("total_count") or 0) if isinstance(payload, dict) else 0
        collected.extend(batch)
        if not batch or len(collected) >= total:
            break
        page += 1
    if total != len(collected):
        raise RuntimeError(f"source repository pagination incomplete: fetched {len(collected)} of {total}")
    return collected, total


def fetch_branch_commits(collector: Collector, repository: dict, branch: str,
                         start: datetime, end: datetime, page_size: int) -> list[dict]:
    repository_id = int(repository["id"])
    safe_branch = quote(branch, safe="")
    page = 1
    found: list[dict] = []
    while True:
        query = (f"branch_name={safe_branch}&" + urlencode({
            "page": page, "limit": page_size,
            "order_by": "last_scanned_date", "direction": "desc",
        }))
        payload = collector.api(
            f"source-commits-r{repository_id}-b{stable_key(branch)}-p{page:04d}",
            f"/xray/api/v1/git/repositories/{repository_id}/commits?{query}",
        )
        batch = rows(payload, "commits")
        for commit in batch:
            scanned_at = parse_time(commit.get("scan_date"))
            if scanned_at and start <= scanned_at <= end:
                found.append({**commit, "repository_id": repository_id,
                              "repository_name": repository.get("name"), "branch_name": branch})
        total = int(payload.get("total_count") or 0) if isinstance(payload, dict) else 0
        oldest = min((parse_time(row.get("scan_date")) for row in batch), default=None)
        if not batch or page * page_size >= total or (oldest and oldest < start):
            break
        page += 1
    return found


def fetch_scan_result(collector: Collector, commit: dict) -> tuple[dict, dict]:
    repository_id = int(commit["repository_id"])
    commit_hash = str(commit["hash"])
    branch = str(commit["branch_name"])
    query = urlencode({"branch_name": branch})
    payload = collector.api(
        f"source-scan-r{repository_id}-{commit_hash[:12]}-{stable_key(branch)}",
        f"/xray/api/v1/git/repositories/{repository_id}/commits/{quote(commit_hash, safe='')}/scan-results?{query}",
    )
    return commit, payload if isinstance(payload, dict) else {}


def count_optional_list(scan_results: list[dict], *names: str) -> tuple[int | None, int]:
    present = 0
    total = 0
    for result in scan_results:
        scan = result.get("scan_results") or {}
        for name in names:
            if name in scan:
                present += 1
                value = scan.get(name)
                total += len(value) if isinstance(value, list) else 0
                break
    return (total if present else None), present


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect weekly JFrog source-code scan evidence")
    parser.add_argument("--server-id", required=True)
    parser.add_argument("--date-from", required=True)
    parser.add_argument("--date-to", required=True)
    parser.add_argument("--raw-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--page-size", type=int, default=100)
    parser.add_argument("--max-workers", type=int, default=4)
    args = parser.parse_args()

    start, end = parse_time(args.date_from), parse_time(args.date_to)
    if not start or not end or end < start:
        parser.error("date bounds must be valid RFC3339 values with end >= start")

    collector = Collector(args.server_id, args.raw_dir)
    collected_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    try:
        repositories, repository_total = fetch_repositories(collector, args.page_size)
    except RuntimeError as exc:
        diagnostic = str(exc)
        lowered = diagnostic.lower()
        status = "permission_denied" if "403" in lowered else (
            "unsupported" if "404" in lowered else "collection_failed")
        result = {"schema_version": "1.0", "status": status, "collected_at": collected_at,
                  "period": {"start": args.date_from, "end": args.date_to},
                  "reason": diagnostic, "metrics": {}, "scanner_coverage": {}, "sources": collector.sources}
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(args.output)
        return 0

    eligible = []
    for repository in repositories:
        last_scan = parse_time(repository.get("last_scanned_date"))
        if last_scan and last_scan >= start:
            eligible.append(repository)

    commits: list[dict] = []
    collection_errors: list[str] = []
    branch_jobs = [(repository, str(branch)) for repository in eligible
                   for branch in (repository.get("scanned_branches") or []) if branch]
    with ThreadPoolExecutor(max_workers=max(1, min(args.max_workers, len(branch_jobs) or 1))) as pool:
        futures = {pool.submit(fetch_branch_commits, collector, repository, branch,
                               start, end, args.page_size): (repository, branch)
                   for repository, branch in branch_jobs}
        for future in as_completed(futures):
            repository, branch = futures[future]
            try:
                commits.extend(future.result())
            except RuntimeError as exc:
                collection_errors.append(
                    f"commit listing failed for repository {repository.get('id')} branch {branch}: {exc}")

    # A commit can be visible on more than one branch. Preserve scan-event counts,
    # but retrieve and aggregate its findings only once per repository and commit.
    unique_commits = {}
    for commit in commits:
        unique_commits.setdefault((commit["repository_id"], commit["hash"]), commit)
    scan_payloads: list[dict] = []
    with ThreadPoolExecutor(max_workers=max(1, min(args.max_workers, len(unique_commits) or 1))) as pool:
        futures = {pool.submit(fetch_scan_result, collector, commit): commit
                   for commit in unique_commits.values()}
        for future in as_completed(futures):
            commit = futures[future]
            try:
                commit, payload = future.result()
                scan_payloads.append({**payload, "scan_date": commit.get("scan_date")})
            except RuntimeError as exc:
                collection_errors.append(
                    f"scan results failed for repository {commit.get('repository_id')} commit {commit.get('hash')}: {exc}")

    cves = []
    operational_risks = []
    sbom = []
    services = []
    for payload in scan_payloads:
        scan = payload.get("scan_results") or {}
        cves.extend(scan.get("cves") or [])
        operational_risks.extend(scan.get("operational_risks") or [])
        sbom.extend(scan.get("sbom") or [])
        services.extend(scan.get("services") or [])
    severities = Counter(str(row.get("severity") or row.get("jfrog_severity") or "Unknown") for row in cves)
    fixable = sum(any((component.get("fixed_versions") or []) for component in row.get("components") or []) for row in cves)
    scanner_counts = {
        "secrets": count_optional_list(scan_payloads, "secrets", "secret_findings"),
        "iac": count_optional_list(scan_payloads, "iac", "iac_findings"),
        "sast": count_optional_list(scan_payloads, "sast", "sast_findings"),
    }
    repositories_in_period = {int(row["repository_id"]) for row in commits}
    result = {
        "schema_version": "1.0", "status": ("partial" if collection_errors else
            ("available" if commits else "no_data")),
        "collected_at": collected_at, "source": "JFrog Xray source-code scan APIs",
        "period": {"start": args.date_from, "end": args.date_to},
        "metrics": {
            "repositories_visible": repository_total,
            "repositories_scanned_in_period": len(repositories_in_period),
            "commit_scan_events": len({(row["repository_id"], row["branch_name"], row["hash"]) for row in commits}),
            "unique_commits_scanned": len(unique_commits),
            "cve_findings": len(cves), "critical_cve_findings": severities.get("Critical", 0),
            "high_cve_findings": severities.get("High", 0), "fixable_cve_findings": fixable,
            "sbom_components": len(sbom), "operational_risk_findings": len(operational_risks),
            "source_service_findings": len(services),
            "secret_findings": scanner_counts["secrets"][0],
            "iac_findings": scanner_counts["iac"][0],
            "sast_findings": scanner_counts["sast"][0],
        },
        "scanner_coverage": {name: {"scan_results_exposing_field": present,
                                     "status": "available" if present else "unavailable"}
                             for name, (_count, present) in scanner_counts.items()},
        "severity_counts": dict(severities),
        "repositories": [{"id": row.get("id"), "name": row.get("name"),
                           "last_scanned_date": row.get("last_scanned_date")} for row in eligible],
        "collection": {"repositories_queried": len(eligible), "branches_queried": len(branch_jobs),
                       "unique_commits_retrieved": len(unique_commits), "complete": not collection_errors,
                       "errors": collection_errors},
        "limitations": [
            "Counts describe source-code scan results whose commit scan_date falls inside the report period.",
            "Repeated scans of the same commit are not distinguishable because the API returns combined findings.",
            "A missing scanner-specific response field is unavailable, not zero.",
        ],
        "sources": sorted(collector.sources, key=lambda item: item["id"]),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
