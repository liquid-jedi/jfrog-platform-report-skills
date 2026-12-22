#!/usr/bin/env python3
"""Collect current JFrog Runtime image posture with complete pagination.

Runtime inventory is a current-state view. It is timestamped separately from the
weekly activity period and must never be presented as reconstructed history.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode


PAGE_SIZE = 500
DEFAULT_ENRICHMENT_LIMIT = 10


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def status_from_error(text: str) -> str:
    lowered = text.lower()
    if "403" in lowered or "forbidden" in lowered or "permission" in lowered:
        return "permission_denied"
    if "404" in lowered or "not found" in lowered:
        return "unsupported"
    if "license" in lowered or "not entitled" in lowered:
        return "unlicensed"
    return "collection_failed"


class RuntimeClient:
    def __init__(self, server: str, raw_dir: Path):
        self.server = server
        self.raw_dir = raw_dir
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        self.sources: list[dict] = []

    def page(self, page_num: int) -> dict:
        query = urlencode({
            "timePeriod": "now",
            "page_num": page_num,
            "num_of_rows": PAGE_SIZE,
            "statistics": "true",
            "filters": "",
        })
        endpoint = f"/runtime/api/v1/live/images?{query}"
        command = ["jf", "api", "--server-id", self.server, endpoint, "--timeout", "120"]
        result = subprocess.run(command, capture_output=True, text=True, timeout=135)
        if result.returncode:
            raise RuntimeError((result.stderr or result.stdout).strip() or "Runtime request failed")
        try:
            payload = json.loads(result.stdout or "null")
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Runtime returned non-JSON: {exc}") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("images"), list):
            raise RuntimeError("Runtime returned an unexpected response shape")
        raw_path = self.raw_dir / f"runtime-images-{page_num:06d}.json"
        blob = (json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n").encode()
        raw_path.write_bytes(blob)
        self.sources.append({
            "endpoint": "/runtime/api/v1/live/images", "method": "GET",
            "raw_file": raw_path.name, "sha256": hashlib.sha256(blob).hexdigest(),
            "collected_at": utc_now(), "complete": True,
        })
        return payload

    def _post(self, endpoint: str, body: str, label: str, content_type: str) -> dict:
        command = ["jf", "api", "--server-id", self.server, "-X", "POST",
                   "-H", f"Content-Type: {content_type}", "--data", body,
                   endpoint, "--timeout", "180"]
        result = subprocess.run(command, capture_output=True, text=True, timeout=195)
        if result.returncode:
            raise RuntimeError((result.stderr or result.stdout).strip() or f"{label} request failed")
        try:
            payload = json.loads(result.stdout or "null")
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"{label} returned non-JSON: {exc}") from exc
        blob = (json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n").encode()
        raw_path = self.raw_dir / f"{label}.json.gz"
        with gzip.open(raw_path, "wb") as handle:
            handle.write(blob)
        self.sources.append({
            "endpoint": endpoint, "method": "POST", "raw_file": raw_path.name,
            "sha256_uncompressed": hashlib.sha256(blob).hexdigest(),
            "collected_at": utc_now(), "complete": True,
        })
        return payload

    def resolve_manifest(self, row: dict, index: int) -> str:
        repository_path = str(row.get("repositoryPath") or "").strip("/")
        tag = str(row.get("riskiestTag") or "").strip("/")
        if "/" not in repository_path or not tag:
            raise RuntimeError("Runtime image does not expose a resolvable repository path and tag")
        repository, image_path = repository_path.split("/", 1)
        manifest_path = f"{image_path}/{tag}/manifest.json"
        aql = (
            f'items.find({{"repo":{json.dumps(repository)},"path":{json.dumps(f"{image_path}/{tag}")},'
            f'"name":"manifest.json"}}).include("repo","path","name").limit(2)'
        )
        payload = self._post("/artifactory/api/search/aql", aql,
                             f"runtime-manifest-{index:03d}", "text/plain")
        matches = payload.get("results") or []
        if len(matches) != 1:
            raise RuntimeError(f"Expected one Docker manifest, found {len(matches)}")
        return f"default/{repository}/{manifest_path}"

    def artifact_summary(self, artifact_path: str, index: int) -> dict:
        return self._post("/xray/api/v2/summary/artifact",
                          json.dumps({"paths": [artifact_path]}, separators=(",", ":")),
                          f"runtime-xray-summary-{index:03d}", "application/json")


def collect(client: RuntimeClient) -> tuple[list[dict], dict[str, int], int]:
    rows: list[dict] = []
    statistics: dict[str, int] = {}
    total: int | None = None
    page_num = 1
    while True:
        payload = client.page(page_num)
        reported = int(payload.get("totalCount") or 0)
        if total is None:
            total = reported
        elif total != reported:
            raise RuntimeError("Runtime total changed during pagination")
        page_rows = payload.get("images") or []
        rows.extend(page_rows)
        for item in payload.get("statistics") or []:
            if item.get("key") is not None:
                statistics[str(item["key"])] = int(item.get("value") or 0)
        if len(rows) >= total:
            break
        if not page_rows:
            raise RuntimeError(f"Runtime pagination stopped after {len(rows)} of {total} rows")
        page_num += 1
    if len(rows) != total:
        raise RuntimeError(f"Runtime pagination incomplete: fetched {len(rows)} of {total}")
    # The Runtime API can legitimately return visually identical rows for image
    # records associated with different internal cluster identities. The public
    # response omits that internal key, so total-count reconciliation is the
    # completeness contract; display-field deduplication would undercount.
    return rows, statistics, page_num


def summarize(rows: list[dict], statistics: dict[str, int], pages: int) -> dict:
    vulnerability_occurrences = Counter()
    scanned = 0
    workloads = 0
    clusters = set()
    for row in rows:
        risk = row.get("riskiestTagVulns") or {}
        if risk.get("isScannedByXray") is True:
            scanned += 1
        for severity in ("critical", "high", "medium", "low", "unknown"):
            vulnerability_occurrences[severity] += int(risk.get(severity) or 0)
        workloads += int(row.get("workloadsCount") or 0)
        clusters.update(row.get("cloudProviders") or [])
    return {
        "schema_version": "1.0",
        "status": "available",
        "collected_at": utc_now(),
        "time_basis": "current_state",
        "source": "JFrog Runtime live images API",
        "collection": {"complete": True, "pages": pages, "rows": len(rows), "time_period": "now"},
        "metrics": {
            "running_images": len(rows),
            "scanned_images": scanned,
            "unscanned_images": len(rows) - scanned,
            "workload_occurrences": workloads,
            "critical_vulnerability_occurrences_on_riskiest_tags": vulnerability_occurrences["critical"],
            "high_vulnerability_occurrences_on_riskiest_tags": vulnerability_occurrences["high"],
            "critical_high_vulnerability_occurrences_on_riskiest_tags": (
                vulnerability_occurrences["critical"] + vulnerability_occurrences["high"]
            ),
            "images_with_critical_applicable_cves": statistics.get("critical_and_applicable_cves"),
            "images_with_malicious_packages": statistics.get("malicious"),
            "images_with_integrity_violations": statistics.get("integrity_violation"),
            "images_from_untrusted_registries": statistics.get("untrusted_registry_images"),
        },
        "severity_occurrences": dict(vulnerability_occurrences),
        "statistics": statistics,
        "top_risky_images": sorted(rows, key=lambda row: int((row.get("riskiestTagVulns") or {}).get("total") or 0), reverse=True)[:10],
        "limitations": [
            "Runtime inventory is a collection-time snapshot and is not attributed to the historical weekly period.",
            "Severity totals are occurrences on each image's riskiest running tag, not distinct CVEs or the complete vulnerability backlog.",
            "Fixability is collected only for the bounded top-risk enrichment; whole-estate fix and validated-in-runtime funnel counts remain unavailable.",
            "The API can return identical display identities for distinct internal image records; the reported total is preserved rather than deduplicated.",
        ],
    }


def risk_score(row: dict) -> tuple[int, int, int]:
    risks = set(row.get("risks") or []) | set(row.get("riskiestTagRisks") or [])
    vulns = row.get("riskiestTagVulns") or {}
    urgent = int("malicious" in risks or "integrity_violation" in risks)
    applicable = int("critical_and_applicable_cves" in risks)
    return urgent, applicable, int(vulns.get("total") or 0)


def summarize_artifact(row: dict, artifact_path: str, payload: dict) -> dict:
    artifacts = payload.get("artifacts") or []
    if len(artifacts) != 1:
        errors = payload.get("errors") or []
        detail = errors[0].get("error") if errors else "Xray artifact summary returned no artifact"
        raise RuntimeError(str(detail))
    issues = [item for item in (artifacts[0].get("issues") or [])
              if str(item.get("issue_type") or "").lower() == "security"]
    severe = [item for item in issues if str(item.get("severity") or "").lower() in {"critical", "high"}]

    def has_fix(issue: dict) -> bool:
        return any(component.get("fixed_versions") for component in (issue.get("components") or []))

    def applicable(issue: dict) -> bool:
        return any(str(detail.get("result") or "").lower() == "applicable"
                   for detail in (issue.get("applicability_details") or []))

    severe_applicable = [item for item in severe if applicable(item)]
    cves = sorted({cve.get("cve") for item in severe for cve in (item.get("cves") or []) if cve.get("cve")})
    fixed_versions = sorted({version for item in severe for component in (item.get("components") or [])
                             for version in (component.get("fixed_versions") or [])})
    return {
        "registry": row.get("registry"), "repository_path": row.get("repositoryPath"),
        "image": row.get("name"), "tag": row.get("riskiestTag"), "artifact_path": artifact_path,
        "security_findings": len(issues), "critical_high_findings": len(severe),
        "fixable_critical_high_findings": sum(has_fix(item) for item in severe),
        "applicable_critical_high_findings": len(severe_applicable),
        "fixable_applicable_critical_high_findings": sum(has_fix(item) for item in severe_applicable),
        "critical_high_cves_count": len(cves), "critical_high_cve_sample": cves[:20],
        "fixed_versions_count": len(fixed_versions), "fixed_version_sample": fixed_versions[:20],
    }


def enrich_top_risk(client: RuntimeClient, rows: list[dict], limit: int) -> dict:
    if limit <= 0:
        return {"status": "not_requested", "requested_limit": limit, "images": [],
                "reason": "Runtime-to-Xray fix enrichment was disabled."}
    candidates = [row for row in rows if risk_score(row) > (0, 0, 0)]
    selected = sorted(candidates, key=risk_score, reverse=True)[:limit]
    enriched, failures = [], []
    for index, row in enumerate(selected, 1):
        identity = {"repository_path": row.get("repositoryPath"), "tag": row.get("riskiestTag")}
        try:
            path = client.resolve_manifest(row, index)
            enriched.append(summarize_artifact(row, path, client.artifact_summary(path, index)))
        except RuntimeError as exc:
            failures.append({**identity, "reason": str(exc)})
    status = "available" if enriched and not failures else "partial" if enriched else "unavailable"
    return {
        "status": status, "requested_limit": limit, "candidates": len(candidates),
        "images_selected": len(selected), "images_enriched": len(enriched),
        "images": enriched, "failures": failures,
        "metrics": {
            "critical_high_findings": sum(item["critical_high_findings"] for item in enriched),
            "fixable_critical_high_findings": sum(item["fixable_critical_high_findings"] for item in enriched),
            "applicable_critical_high_findings": sum(item["applicable_critical_high_findings"] for item in enriched),
            "fixable_applicable_critical_high_findings": sum(item["fixable_applicable_critical_high_findings"] for item in enriched),
        } if enriched else {},
        "scope_note": "Fixability covers only the bounded, successfully enriched top-risk running images.",
    }


def comparable_snapshots(snapshot_root: Path, period_key: str) -> list[dict]:
    snapshots = []
    for path in sorted(snapshot_root.glob("*.json")):
        if path.stem == period_key:
            continue
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if value.get("status") == "available" and value.get("time_basis") == "current_state":
            snapshots.append(value)
    return snapshots


def attach_trend(result: dict, prior: list[dict]) -> None:
    series = prior + [result]
    series.sort(key=lambda item: str(item.get("collected_at") or ""))
    result["running_image_trend"] = [
        {
            "date": item.get("collected_at"),
            "period_key": (item.get("snapshot") or {}).get("period_key"),
            "running_image_tags": (item.get("metrics") or {}).get("running_images"),
            "critical_high_applicable": (item.get("metrics") or {}).get("images_with_critical_applicable_cves"),
            "xray_scanned_images": (item.get("metrics") or {}).get("scanned_images"),
            "untrusted_registry_images": (item.get("metrics") or {}).get("images_from_untrusted_registries"),
        } for item in series[-8:]
    ]
    result["trend_status"] = "available" if len(series) >= 2 else "baseline"


def write_snapshot(result: dict, snapshot_root: Path, period_key: str) -> Path:
    snapshot_root.mkdir(parents=True, exist_ok=True)
    result["snapshot"] = {"period_key": period_key, "classification": "current_state",
                          "collected_at": result.get("collected_at")}
    path = snapshot_root / f"{period_key}.json"
    temporary = snapshot_root / f".{period_key}.tmp"
    temporary.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect current JFrog Runtime image posture")
    parser.add_argument("--server-id", required=True)
    parser.add_argument("--raw-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--snapshot-root", type=Path)
    parser.add_argument("--period-key")
    parser.add_argument("--enrich-top", type=int, default=DEFAULT_ENRICHMENT_LIMIT)
    args = parser.parse_args()
    client = RuntimeClient(args.server_id, args.raw_dir)
    try:
        rows, statistics, pages = collect(client)
        result = summarize(rows, statistics, pages)
        result["fix_enrichment"] = enrich_top_risk(client, rows, args.enrich_top)
        if args.snapshot_root and args.period_key:
            result["snapshot"] = {"period_key": args.period_key, "classification": "current_state",
                                  "collected_at": result.get("collected_at")}
            prior = comparable_snapshots(args.snapshot_root, args.period_key)
            attach_trend(result, prior)
    except RuntimeError as exc:
        result = {
            "schema_version": "1.0", "status": status_from_error(str(exc)),
            "collected_at": utc_now(), "time_basis": "current_state",
            "source": "JFrog Runtime live images API", "reason": str(exc),
            "collection": {"complete": False}, "metrics": {}, "top_risky_images": [],
            "limitations": ["Unavailable Runtime values are not converted to zero."],
        }
    result["raw_manifest"] = client.sources
    if result.get("status") == "available" and args.snapshot_root and args.period_key:
        result["snapshot_path"] = str(write_snapshot(result, args.snapshot_root, args.period_key))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
