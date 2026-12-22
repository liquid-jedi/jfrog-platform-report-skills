#!/usr/bin/env python3
"""Attach timestamped current-state evidence without changing period metrics."""

import argparse
import json
from pathlib import Path

from enrich_report_modules import build_access_governance, metric


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--ai-catalog-evidence", type=Path)
    parser.add_argument("--access-governance-evidence", type=Path)
    parser.add_argument("--apptrust-evidence", type=Path)
    parser.add_argument("--source-security-evidence", type=Path)
    parser.add_argument("--runtime-evidence", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = load(args.report)

    if args.ai_catalog_evidence:
        evidence = load(args.ai_catalog_evidence)
        inventory = evidence.get("inventory") or {}
        models = inventory.get("models") or {}
        mcps = inventory.get("mcp_servers") or {}
        skills = inventory.get("skills") or {}
        plugins = inventory.get("plugins") or {}
        shadow = evidence.get("shadow_ai") or {}
        gateway = evidence.get("gateway_activity") or {}
        observed = []
        for mid, label, value, unit, formula in [
            ("ai-detected-models", "Detected models", models.get("detected"), "models", "inventory.models.detected"),
            ("ai-allowed-models", "Allowed models", models.get("allowed"), "models", "inventory.models.allowed"),
            ("ai-allowed-mcp-servers", "Allowed MCP servers", mcps.get("allowed"), "servers", "inventory.mcp_servers.allowed"),
            ("ai-registered-skills", "Registered agent skills", skills.get("total"), "skills", "inventory.skills.total"),
            ("ai-scanned-skills", "Security-scanned skills", skills.get("scanned"), "skills", "inventory.skills.scanned"),
            ("ai-not-malicious-skills", "Skills scanned as not malicious", (skills.get("security_counts") or {}).get("not_malicious"), "skills", "inventory.skills.security_counts.not_malicious"),
            ("ai-malicious-skills", "Skills classified malicious", (skills.get("security_counts") or {}).get("malicious"), "skills", "inventory.skills.security_counts.malicious"),
            ("ai-suspicious-skills", "Skills classified suspicious", (skills.get("security_counts") or {}).get("suspicious"), "skills", "inventory.skills.security_counts.suspicious"),
            ("ai-unscanned-skills", "Skills not scanned", (skills.get("security_counts") or {}).get("not_scanned"), "skills", "inventory.skills.security_counts.not_scanned"),
            ("ai-scanning-skills", "Skills still scanning", (skills.get("security_counts") or {}).get("scanning"), "skills", "inventory.skills.security_counts.scanning"),
            ("ai-vulnerable-skills", "Skills with vulnerable dependencies", (skills.get("vulnerability_counts") or {}).get("vulnerable"), "skills", "inventory.skills.vulnerability_counts.vulnerable"),
            ("ai-skills-without-project", "Skills not linked to a project", (skills.get("project_counts") or {}).get("unlinked"), "skills", "inventory.skills.project_counts.unlinked"),
            ("ai-registered-plugins", "Registered agent plugins", plugins.get("total"), "plugins", "inventory.plugins.total"),
            ("ai-malicious-mcp", "MCP servers classified malicious", (mcps.get("security_counts") or {}).get("malicious"), "servers", "inventory.mcp_servers.security_counts.malicious"),
            ("ai-suspicious-mcp", "MCP servers classified suspicious", (mcps.get("security_counts") or {}).get("suspicious"), "servers", "inventory.mcp_servers.security_counts.suspicious"),
            ("ai-malicious-plugins", "Plugins classified malicious", (plugins.get("security_counts") or {}).get("malicious"), "plugins", "inventory.plugins.security_counts.malicious"),
            ("ai-suspicious-plugins", "Plugins classified suspicious", (plugins.get("security_counts") or {}).get("suspicious"), "plugins", "inventory.plugins.security_counts.suspicious"),
            ("ai-malicious-models", "Models classified malicious", (models.get("security_counts") or {}).get("malicious"), "models", "inventory.models.security_counts.malicious"),
            ("ai-shadow-models", "Shadow AI models detected", shadow.get("detected"), "models", "shadow_ai.detected"),
            ("ai-shadow-managed", "Detected models under governance", shadow.get("managed"), "models", "shadow_ai.managed"),
            ("ai-shadow-unmanaged", "Detected models not yet governed", shadow.get("unmanaged"), "models", "shadow_ai.unmanaged"),
            ("ai-live-models", "Live models", gateway.get("live_models"), "models", "gateway_activity.live_models"),
            ("ai-gateway-requests", "AI gateway requests", gateway.get("requests"), "requests", "gateway_activity.requests"),
        ]:
            if value is not None:
                observed.append(metric(mid, label, value, unit, "observed", evidence.get("source", "AI Catalog collector"), formula))
        report["current_ai_security"] = {
            "status": evidence.get("status") or "available",
            "as_of": evidence.get("security_collected_at") or evidence.get("collected_at"),
            "metrics": observed, "inventory": inventory, "shadow_ai": shadow,
            "gateway_activity": gateway, "evidence_limitations": evidence.get("limitations") or [],
            "collection_quality": evidence.get("collection_quality") or {}, "source": evidence.get("source"),
            "note": "Current posture is timestamped and is not attributed to the historical report month or included in period trends.",
        }

    if args.access_governance_evidence:
        report["access_governance"] = build_access_governance(load(args.access_governance_evidence))
        executive = report.setdefault("executive_signals", [])
        existing = {item.get("id") for item in executive}
        curation_users = next((item for item in (report.get("curation") or {}).get("metrics", [])
                               if item.get("id") == "curation-users"), None)
        if curation_users and "curation-users" not in existing:
            executive.append(curation_users)
        access_metrics = {item.get("id"): item for item in report["access_governance"].get("metrics", [])}
        for metric_id in ("access-long-lived", "access-non-expiring"):
            if metric_id not in existing and access_metrics.get(metric_id):
                executive.append(access_metrics[metric_id])

    if args.apptrust_evidence:
        evidence = load(args.apptrust_evidence)
        inventory = evidence.get("inventory") or {}
        governance = evidence.get("release_governance") or {}
        attestations = evidence.get("evidence") or {}
        status = evidence.get("status") or "unavailable"
        metrics = []
        for mid, label, value, unit, classification, formula, risk_state in [
            ("apptrust-applications", "Applications", inventory.get("applications_total"), "applications", "observed", "count visible applications", "neutral"),
            ("apptrust-production", "Production applications", (inventory.get("maturity") or {}).get("production"), "applications", "derived", "count(maturity = production)", "neutral"),
            ("apptrust-critical", "Critical applications", (inventory.get("criticality") or {}).get("critical"), "applications", "derived", "count(criticality = critical)", "neutral"),
            ("apptrust-unowned", "Applications without an owner", inventory.get("unowned"), "applications", "derived", "count(owners is empty)", "bad"),
            ("apptrust-critical-unowned", "Critical applications without an owner", inventory.get("critical_unowned"), "applications", "derived", "count(criticality = critical and owners is empty)", "bad"),
            ("apptrust-versions", "Enriched application versions", governance.get("versions_total"), "versions", "observed", "count versions on high-value applications", "neutral"),
            ("apptrust-trusted-releases", "Trusted releases", governance.get("trusted_releases"), "versions", "derived", "count(releaseStatus = TRUSTED_RELEASE)", "good"),
            ("apptrust-failed-promotions", "Failed or rejected promotions", (
                sum(governance["promotion_status"].get(key, 0) for key in ("FAILED", "REJECTED"))
                if "promotion_status" in governance else None
            ), "promotions", "derived", "count(status in FAILED, REJECTED)", "bad"),
            ("apptrust-verified-evidence", "Verified evidence records", attestations.get("verified"), "records", "derived", "count(verified = true)", "good"),
            ("apptrust-unverified-evidence", "Unverified evidence records", attestations.get("unverified"), "records", "derived", "count(verified = false)", "bad"),
            ("apptrust-gate-certifications", "Gate certification evidence", attestations.get("gate_certifications"), "records", "derived", "count(predicate slug contains gate)", "good"),
        ]:
            if value is not None:
                item = metric(mid, label, value, unit, classification, evidence.get("source", "JFrog OneModel AppTrust GraphQL"), formula)
                item["risk_state"] = risk_state
                metrics.append(item)
        report["apptrust"] = {
            "status": status, "collected_at": evidence.get("collected_at"), "metrics": metrics,
            "inventory": inventory, "release_governance": governance, "evidence": attestations,
            "applications": evidence.get("applications") or [], "limitations": evidence.get("limitations") or [],
            "reason": evidence.get("reason"), "collection": evidence.get("collection") or {},
        }
        if status == "available":
            executive = report.setdefault("executive_signals", [])
            existing = {item.get("id") for item in executive}
            by_id = {item.get("id"): item for item in metrics}
            for metric_id in ("apptrust-critical-unowned", "apptrust-failed-promotions", "apptrust-unverified-evidence"):
                if metric_id not in existing and by_id.get(metric_id):
                    executive.append(by_id[metric_id])

    if args.source_security_evidence:
        evidence = load(args.source_security_evidence)
        values = evidence.get("metrics") or {}
        status = evidence.get("status") or "unavailable"
        source_metrics = []
        definitions = [
            ("jas-source-repositories", "Git repositories scanned in period", "repositories_scanned_in_period", "repositories", "observed", "distinct repository_id among commits with scan_date inside period"),
            ("jas-source-commit-scans", "Source commit scan events", "commit_scan_events", "scans", "observed", "distinct repository + branch + commit inside period"),
            ("jas-source-cves", "Source CVE findings", "cve_findings", "findings", "observed", "sum CVE rows returned for unique repository commits"),
            ("jas-source-critical-cves", "Critical source CVE findings", "critical_cve_findings", "findings", "derived", "count(source CVE severity = Critical)"),
            ("jas-source-fixable-cves", "Source CVE findings with a fix", "fixable_cve_findings", "findings", "derived", "count(CVE component has one or more fixed_versions)"),
            ("jas-source-operational-risks", "Source operational-risk findings", "operational_risk_findings", "findings", "observed", "sum operational_risks rows"),
            ("jas-source-sbom-components", "Source SBOM components", "sbom_components", "components", "observed", "sum SBOM component rows"),
            ("jas-source-services", "Source service findings", "source_service_findings", "findings", "observed", "sum services rows returned by source scan results"),
            ("jas-source-secrets", "Source secret findings", "secret_findings", "findings", "observed", "sum secret findings when the API exposes a Secrets field"),
            ("jas-source-iac", "Source IaC findings", "iac_findings", "findings", "observed", "sum IaC findings when the API exposes an IaC field"),
            ("jas-source-sast", "Source SAST findings", "sast_findings", "findings", "observed", "sum SAST findings when the API exposes a SAST field"),
        ]
        for mid, label, key, unit, classification, formula in definitions:
            value = values.get(key)
            if value is not None:
                item = metric(mid, label, value, unit, classification,
                              evidence.get("source", "JFrog Xray source-code scan APIs"), formula)
                item["time_basis"] = "period_activity"
                source_metrics.append(item)
        jas = report.setdefault("jas", {"status": "unavailable", "metrics": []})
        existing = {item.get("id") for item in jas.setdefault("metrics", [])}
        jas["metrics"].extend(item for item in source_metrics if item["id"] not in existing)
        jas["source_scans"] = {
            "status": status, "collected_at": evidence.get("collected_at"),
            "period": evidence.get("period"), "scanner_coverage": evidence.get("scanner_coverage") or {},
            "severity_counts": evidence.get("severity_counts") or {},
            "collection": evidence.get("collection") or {},
            "limitations": evidence.get("limitations") or [], "reason": evidence.get("reason"),
        }
        unavailable_scanners = sorted(name for name, details in (evidence.get("scanner_coverage") or {}).items()
                                      if details.get("status") != "available")
        if status == "available" and not unavailable_scanners:
            jas["status"] = "available"
            jas["coverage_reason"] = "Configuration, applicability and all scanner-specific source fields were available for this period."
        else:
            jas["status"] = "partial" if status not in {"permission_denied", "unsupported", "collection_failed"} else status
            missing = ", ".join(name.upper() for name in unavailable_scanners)
            jas["coverage_reason"] = (
                f"Source scan evidence was collected, but {missing} fields were not returned and are unavailable rather than zero. "
                "Binary/release remediation lifecycle evidence is also not collected."
                if missing else
                f"Source scan evidence is {status.replace('_', ' ')}; available JAS configuration and applicability evidence remain partial."
            )
        prior_note = str(jas.get("note") or "").strip()
        source_note = (
            "Period source-code scan evidence is included. Scanner-specific fields are shown only when the API returned them; "
            "an omitted Secrets, IaC or SAST field is unavailable rather than zero."
            if status in {"available", "no_data"} else
            f"Source-code scan evidence is {status.replace('_', ' ')} and is not converted to zero."
        )
        jas["note"] = " ".join(part for part in (prior_note, source_note) if part)

    if args.runtime_evidence:
        evidence = load(args.runtime_evidence)
        values = evidence.get("metrics") or {}
        fix_enrichment = evidence.get("fix_enrichment") or {}
        fix_values = fix_enrichment.get("metrics") or {}
        definitions = [
            ("runtime-images", "Running images", "running_images", "images", "observed", "count completely paginated live image rows", "neutral"),
            ("runtime-scanned-images", "Running images scanned by Xray", "scanned_images", "images", "derived", "count(riskiestTagVulns.isScannedByXray = true)", "good"),
            ("runtime-unscanned-images", "Running images not scanned by Xray", "unscanned_images", "images", "derived", "running images - scanned images", "bad"),
            ("runtime-critical-high", "Critical and high occurrences on riskiest tags", "critical_high_vulnerability_occurrences_on_riskiest_tags", "occurrences", "derived", "sum critical + high occurrences on each image's riskiest tag", "bad"),
            ("runtime-critical-applicable", "Images with critical applicable CVEs", "images_with_critical_applicable_cves", "images", "observed", "Runtime statistics key critical_and_applicable_cves", "bad"),
            ("runtime-malicious-packages", "Images flagged for malicious packages", "images_with_malicious_packages", "images", "observed", "Runtime statistics key malicious", "bad"),
            ("runtime-integrity-violations", "Images with integrity violations", "images_with_integrity_violations", "images", "observed", "Runtime statistics key integrity_violation", "bad"),
            ("runtime-untrusted-images", "Images from untrusted registries", "images_from_untrusted_registries", "images", "observed", "Runtime statistics key untrusted_registry_images", "bad"),
        ]
        runtime_metrics = []
        for mid, label, key, unit, classification, formula, risk_state in definitions:
            value = values.get(key)
            if value is not None:
                item = metric(mid, label, value, unit, classification, evidence.get("source"), formula)
                item["risk_state"] = risk_state
                item["time_basis"] = "current_state"
                runtime_metrics.append(item)
        for mid, label, key, unit, formula, risk_state in [
            ("runtime-enriched-images", "Top-risk running images enriched with Xray", "images_enriched", "images",
             "count successfully resolved through Artifactory manifest and Xray artifact summary", "neutral"),
            ("runtime-fixable-critical-high", "Fixable critical/high findings in enriched images",
             "fixable_critical_high_findings", "findings",
             "count critical/high Xray issues with at least one component fixed_versions value in bounded enrichment", "neutral"),
            ("runtime-fixable-applicable", "Fixable applicable critical/high findings in enriched images",
             "fixable_applicable_critical_high_findings", "findings",
             "count critical/high issues marked applicable with at least one component fixed_versions value in bounded enrichment", "neutral"),
        ]:
            value = fix_enrichment.get(key) if key == "images_enriched" else fix_values.get(key)
            if value is not None and fix_enrichment.get("status") in {"available", "partial"}:
                item = metric(mid, label, value, unit, "derived", "JFrog Runtime + Artifactory AQL + Xray artifact summary", formula)
                item["risk_state"] = risk_state
                item["time_basis"] = "current_state"
                item["scope"] = fix_enrichment.get("scope_note")
                runtime_metrics.append(item)
        report["runtime"] = {
            "status": evidence.get("status") or "unavailable",
            "collected_at": evidence.get("collected_at"), "time_basis": "current_state",
            "metrics": runtime_metrics, "top_risky_images": evidence.get("top_risky_images") or [],
            "fix_enrichment": fix_enrichment,
            "running_image_trend": evidence.get("running_image_trend") or [],
            "trend_status": evidence.get("trend_status") or "unavailable",
            "limitations": evidence.get("limitations") or [], "reason": evidence.get("reason"),
            "collection": evidence.get("collection") or {},
            "note": "Current Runtime posture is timestamped separately from weekly activity. Fixability is bounded to successfully enriched top-risk images; runtime-validation funnel counts remain unavailable unless a supported source returns them.",
        }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
