#!/usr/bin/env python3
"""Perform lightweight, read-only capability discovery for one JFrog instance."""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode


def status_from_failure(text: str) -> str:
    lowered = text.lower()
    if "403" in lowered or "forbidden" in lowered or "permission" in lowered:
        return "permission_denied"
    if "license" in lowered or "not entitled" in lowered:
        return "unlicensed"
    if "404" in lowered or "not found" in lowered or "cannot query field" in lowered:
        return "unsupported"
    return "collection_failed"


def probe(server: str, path: str, *, body: dict | None = None) -> tuple[str, object | None, str | None]:
    command = ["jf", "api", "--server-id", server, path, "--timeout", "60"]
    temp = None
    if body is not None:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(body, handle, separators=(",", ":")); temp = Path(handle.name)
        command += ["-X", "POST", "-H", "Content-Type: application/json", "--input", str(temp)]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=75)
    finally:
        if temp:
            temp.unlink(missing_ok=True)
    if result.returncode:
        reason = (result.stderr or result.stdout or "No diagnostic").strip()
        return status_from_failure(reason), None, reason
    try:
        return "available", json.loads(result.stdout or "null"), None
    except json.JSONDecodeError as exc:
        return "collection_failed", None, f"Non-JSON response: {exc}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Discover supported JFrog report capabilities")
    parser.add_argument("--server", required=True); parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    capabilities = {}

    art_status, repositories, art_reason = probe(args.server, "/artifactory/api/repositories")
    if art_status != "available":
        raise RuntimeError(f"Artifactory capability discovery failed: {art_reason}")
    repositories = repositories if isinstance(repositories, list) else []
    capabilities["artifactory"] = {"status": "available", "detail": f"{len(repositories)} visible repositories"}

    xray_status, _xray, xray_reason = probe(args.server, "/xray/api/v2/watches")
    capabilities["xray"] = {"status": xray_status, "reason": xray_reason}

    query = urlencode({"num_of_rows": 1, "include_total": "true", "dry_run": "false"})
    curation_status, _curation, curation_reason = probe(args.server, f"/xray/api/v1/curation/audit/packages?{query}")
    capabilities["curation"] = {"status": curation_status, "reason": curation_reason}

    apptrust_query = {"query": "query { applications { searchApplications(first: 1, where: {}) { totalCount } } }"}
    apptrust_status, apptrust, apptrust_reason = probe(args.server, "/onemodel/api/v1/graphql", body=apptrust_query)
    if apptrust_status == "available" and isinstance(apptrust, dict) and apptrust.get("errors"):
        apptrust_reason = "; ".join(str(item.get("message") or item) for item in apptrust["errors"])
        apptrust_status = status_from_failure(apptrust_reason)
    capabilities["apptrust"] = {"status": apptrust_status, "reason": apptrust_reason}

    access_status, _access, access_reason = probe(args.server, "/access/api/v1/oidc")
    capabilities["access"] = {"status": access_status, "reason": access_reason}

    ai_types = {"AIEditorExtensions", "AgentPackages", "AgentPlugins", "HuggingFaceML", "MachineLearning", "Skills"}
    ai_repositories = sum(row.get("packageType") in ai_types for row in repositories)
    capabilities["ai-security"] = {
        "status": "available" if ai_repositories else "no_data",
        "detail": f"{ai_repositories} AI/model/agent repositories visible; registry entitlement is verified during selected collection",
    }
    capabilities["jas"] = {
        "status": "feature_detect_during_collection" if xray_status == "available" else "unavailable",
        "detail": "Applicability and advanced-scanner evidence are detected from supported Xray responses when selected.",
    }
    runtime_query = urlencode({"timePeriod": "now", "page_num": 1, "num_of_rows": 1,
                               "statistics": "true", "filters": ""})
    runtime_status, _runtime, runtime_reason = probe(args.server, f"/runtime/api/v1/live/images?{runtime_query}")
    capabilities["runtime"] = {
        "status": runtime_status, "reason": runtime_reason,
        "detail": "Current Runtime image posture is collected from the read-only live images API when available.",
    }
    result = {
        "schema_version": "1.0", "server_id": args.server,
        "verified_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "capabilities": capabilities,
        "note": "Discovery is lightweight. Available proves the read surface is reachable, not that a full collection will contain data.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
