#!/usr/bin/env python3
"""Canonical read-only weekly live-report orchestrator.

The runner keeps period activity and current posture separate. Optional product
collectors may fail without suppressing the base report, but their failure is
persisted and rendered as unavailable/partial rather than zero.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time as monotonic_time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timezone
from pathlib import Path
from zoneinfo import ZoneInfo


HERE = Path(__file__).resolve().parent


def normalize_period_bound(value: str, timezone_name: str, *, end: bool) -> str:
    """Return an RFC3339 UTC bound, accepting a local date as a convenience."""
    zone = ZoneInfo(timezone_name)
    if len(value) == 10:
        day = datetime.strptime(value, "%Y-%m-%d").date()
        local = datetime.combine(day, time(23, 59, 59) if end else time.min, zone)
    else:
        local = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if local.tzinfo is None:
            local = local.replace(tzinfo=zone)
    return local.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def normalize_period(date_from: str, date_to: str, timezone_name: str) -> tuple[str, str]:
    start = normalize_period_bound(date_from, timezone_name, end=False)
    end = normalize_period_bound(date_to, timezone_name, end=True)
    if datetime.fromisoformat(end.replace("Z", "+00:00")) < datetime.fromisoformat(start.replace("Z", "+00:00")):
        raise ValueError("report period end precedes start")
    return start, end


def command_plan(args, run_dir: Path, weekly_root: Path) -> list[list[str]]:
    py = sys.executable
    raw = run_dir / "raw"
    seed = run_dir / "ai-security-seed.json"
    ai = run_dir / "ai-security.json"
    traffic = run_dir / "artifactory-traffic.json"
    enriched_report = run_dir / "data.enriched.json"
    traffic_report = run_dir / "data.traffic.json"
    snapshot_root = args.report_root / args.server / "snapshots" / "artifactory-traffic"
    runtime_snapshot_root = args.report_root / args.server / "snapshots" / "runtime"
    commands = [
        [py, str(HERE / "collect_live.py"), "--server", args.server, "--date-from", args.date_from,
         "--date-to", args.date_to, "--timezone", args.timezone, "--cadence", "weekly", "--output", str(run_dir / "evidence.json"),
         "--raw-dir", str(raw)],
        [py, str(HERE / "build_report_from_live_evidence.py"), "--evidence", str(run_dir / "evidence.json"),
         "--raw-dir", str(raw), "--output", str(run_dir / "data.base.json")],
        [py, str(HERE / "enrich_report_modules.py"), "--report", str(run_dir / "data.base.json"),
         "--repositories", str(raw / "artifactory-repositories.json"),
         "--storage", str(raw / "artifactory-storage.json"),
         "--watches", str(raw / "xray-watches.json"),
         "--policies", str(raw / "xray-policies.json"),
         "--indexed", str(raw / "xray-indexed-repositories.json"),
         "--violations", str(raw), "--output", str(enriched_report)],
        [py, str(HERE / "collect_artifactory_traffic.py"), "--server-id", args.server,
         "--snapshot-root", str(snapshot_root), "--output", str(traffic)],
        [py, str(HERE / "apply_traffic_evidence.py"), "--report", str(enriched_report),
         "--traffic", str(traffic), "--output", str(traffic_report)],
        [py, str(HERE / "collect_skill_security.py"), "--server-id", args.server, "--evidence", str(seed),
         "--output", str(ai), "--all-skills"],
        [py, str(HERE / "collect_access_governance.py"), "--server-id", args.server,
         "--output", str(run_dir / "access-governance.json")],
        [py, str(HERE / "collect_apptrust.py"), "--server-id", args.server,
         "--raw-dir", str(raw / "apptrust"), "--output", str(run_dir / "apptrust.json")],
        [py, str(HERE / "collect_source_security.py"), "--server-id", args.server,
         "--date-from", args.date_from, "--date-to", args.date_to,
         "--raw-dir", str(raw / "source-security"), "--output", str(run_dir / "source-security.json")],
        [py, str(HERE / "collect_runtime_security.py"), "--server-id", args.server,
         "--raw-dir", str(raw / "runtime"), "--output", str(run_dir / "runtime.json"),
         "--snapshot-root", str(runtime_snapshot_root), "--period-key", args.period_key,
         "--enrich-top", str(args.runtime_enrich_top)],
        [py, str(HERE / "merge_current_evidence.py"), "--report", str(traffic_report),
         "--ai-catalog-evidence", str(ai), "--access-governance-evidence", str(run_dir / "access-governance.json"),
         "--apptrust-evidence", str(run_dir / "apptrust.json"),
         "--source-security-evidence", str(run_dir / "source-security.json"),
         "--runtime-evidence", str(run_dir / "runtime.json"),
         "--output", str(run_dir / "data.current.json")],
        [py, str(HERE / "apply_weekly_trends.py"), "--report", str(run_dir / "data.current.json"),
         "--weekly-root", str(weekly_root), "--month", args.month, "--timezone", args.timezone,
         "--output", str(run_dir / "data.json")],
        [py, str(HERE / "render_report.py"), "--data", str(run_dir / "data.json"),
         "--template", str(HERE.parent / "assets" / "dashboard.html"), "--output", str(run_dir / "report.html"),
         "--modules", args.modules],
    ]
    return commands


def selected_modules(value: str) -> set[str]:
    if value.strip().lower() in {"all", "full"}:
        return {"executive", "trend", "curation", "artifactory", "xray", "apptrust",
                "ai-security", "access", "jas", "runtime",
                "recommendations", "evidence"}
    return {item.strip() for item in value.split(",") if item.strip()}


def ai_seed(path: Path, supplied: Path | None) -> None:
    if supplied:
        shutil.copyfile(supplied, path)
        return
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    unavailable = lambda reason: {"status": "unavailable", "reason": reason, "visible_assets": []}
    payload = {
        "schema_version": "1.0", "collected_at": now, "status": "partial",
        "source": "Automated weekly AI security collection",
        "inventory": {
            "models": unavailable("No supported model-registry collector supplied"),
            "mcp_servers": unavailable("No supported MCP Registry collector supplied"),
            "skills": unavailable("Skills collector has not completed"),
            "plugins": unavailable("No supported plugin-registry security collector supplied"),
        },
        "limitations": ["Unavailable asset classes are not treated as zero."],
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def execute(command: list[str], required: bool) -> tuple[bool, dict]:
    started = monotonic_time.monotonic()
    result = subprocess.run(command, text=True, capture_output=True)
    diagnostic = {"command": Path(command[1]).name, "required": required, "returncode": result.returncode,
                  "duration_seconds": round(monotonic_time.monotonic() - started, 3),
                  "stdout": result.stdout.strip(), "stderr": result.stderr.strip()}
    if result.returncode and required:
        raise RuntimeError(
            f"{Path(command[1]).name} failed: {(result.stderr or result.stdout).strip()}\n"
            "The installed skill must not be edited in place. Preserve this run's diagnostics, "
            "then upgrade the package or report the collector defect."
        )
    return result.returncode == 0, diagnostic


def run(command: list[str], required: bool, diagnostics: list[dict]) -> bool:
    ok, diagnostic = execute(command, required)
    diagnostics.append(diagnostic)
    return ok


def run_parallel(tasks: list[tuple[list[str], bool]], diagnostics: list[dict]) -> list[bool]:
    """Run independent collectors concurrently and preserve diagnostic order."""
    with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
        futures = [pool.submit(execute, command, required) for command, required in tasks]
        results = [future.result() for future in futures]
    diagnostics.extend(diagnostic for _, diagnostic in results)
    return [ok for ok, _ in results]


def mark_period_completeness(path: Path, completeness: str) -> None:
    value = json.loads(path.read_text(encoding="utf-8"))
    value.setdefault("meta", {})["period_completeness"] = completeness
    value["meta"]["is_partial_period"] = completeness != "complete"
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def validate_full_report(report: dict) -> list[str]:
    """Return promotion-blocking defects for evidence the run demonstrably collected."""
    defects: list[str] = []
    xray = report.get("xray") or {}
    xray_metrics = {row.get("id"): row.get("value") for row in xray.get("metrics") or []}
    required_xray = {"xray-unassigned-policies", "xray-covered-resources"}
    missing_xray = sorted(required_xray - set(xray_metrics))
    if xray.get("status") in {"available", "partial"} and missing_xray:
        defects.append("Xray enrichment metrics missing: " + ", ".join(missing_xray))
    if (xray_metrics.get("xray-applicable") or xray_metrics.get("xray-rescan-required")) and not xray.get("top_cves"):
        defects.append("Xray applicability evidence exists but the CVE summary is empty")

    curation = report.get("curation") or {}
    curation_metrics = {row.get("id"): row.get("value") for row in curation.get("metrics") or []}
    policy_blocks = dict(curation.get("top_block_reasons") or []).get("Policy violations", 0)
    if policy_blocks and not curation.get("top_policies"):
        defects.append("Curation policy violations exist but the blocking-policy summary is empty")

    jas = report.get("jas") or {}
    jas_metrics = {row.get("id") for row in jas.get("metrics") or []}
    if jas.get("status") in {"available", "partial"} and "jas-configured-resources" not in jas_metrics:
        defects.append("JAS enrichment metrics are missing")
    return defects


def progress(message: str) -> None:
    print(message, flush=True)


def collection_preflight(args) -> tuple[Path, dict]:
    if args.preflight_plan:
        path = args.preflight_plan
    else:
        handle, name = tempfile.mkstemp(prefix="jfrog-platform-preflight-", suffix=".json")
        os.close(handle)
        Path(name).unlink(missing_ok=True)
        path = Path(name)
        subprocess.run([
            sys.executable, str(HERE / "preflight_collection.py"), "--server", args.server,
            "--date-from", args.date_from, "--date-to", args.date_to, "--output", str(path),
        ], check=True)
    plan = json.loads(path.read_text(encoding="utf-8"))
    expected = {"server_id": args.server, "date_from": args.date_from, "date_to": args.date_to}
    if any(plan.get(key) != value for key, value in expected.items()):
        raise RuntimeError("collection preflight does not match the selected server and period")
    return path, plan


def print_large_collection_prompt(path: Path, plan: dict) -> None:
    estimate = plan["estimate"]
    print("Large collection detected. No full evidence collection has started.", flush=True)
    for item in plan["workloads"]:
        if item.get("large"):
            raw = item.get("estimated_raw_bytes")
            raw_text = f", about {raw / 1024 ** 3:.2f} GiB raw" if raw else ""
            print(f"• {item['label']}: {item['total_rows']:,} rows, {item['estimated_pages']:,} pages{raw_text}", flush=True)
    print(f"• Estimated API time: {estimate['elapsed_minutes_low']}–{estimate['elapsed_minutes_high']} minutes (rough, not an SLA)", flush=True)
    print("• Agent tokens: raw rows stay out of model context, so token use is not proportional to rows; an exact count cannot be predicted.", flush=True)
    print("• Full mode can consume substantial JFrog read capacity, network, disk and memory. Partial pagination is never promoted.", flush=True)
    print(f"Preflight plan: {path}", flush=True)
    print(f"Acknowledgement fingerprint: {plan['fingerprint']}", flush=True)
    print("Ask the user to choose Full collection or Cancel. Resume Full only with --collection-mode full "
          f"--preflight-plan {path} --large-collection-ack {plan['fingerprint']}", flush=True)


def large_collection_authorized(args, plan: dict) -> bool:
    return not plan.get("large_collection") or (
        args.collection_mode == "full" and args.large_collection_ack == plan.get("fingerprint")
    )


def main() -> int:
    p = argparse.ArgumentParser(description="Generate and promote one live weekly JFrog Platform report")
    p.add_argument("--server", required=True); p.add_argument("--date-from", required=True); p.add_argument("--date-to", required=True)
    p.add_argument("--period-key", required=True); p.add_argument("--month", required=True)
    p.add_argument("--timezone", default="UTC"); p.add_argument("--report-root", required=True, type=Path)
    p.add_argument("--modules", default="full", help="Full or comma-separated dashboard section IDs")
    p.add_argument("--ai-catalog-seed", type=Path, help="Optional same-run supported MCP/model/plugin registry evidence")
    p.add_argument("--period-completeness", choices=("complete", "week_to_date", "explicit"), default="complete")
    p.add_argument("--collection-mode", choices=("auto", "full"), default="auto")
    p.add_argument("--preflight-plan", type=Path)
    p.add_argument("--large-collection-ack")
    p.add_argument("--runtime-enrich-top", type=int, default=10,
                   help="Bounded number of top-risk Runtime images to resolve through Artifactory and Xray; use 0 to disable")
    p.add_argument("--run-id"); p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    args.date_from, args.date_to = normalize_period(args.date_from, args.date_to, args.timezone)
    run_id = args.run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    weekly_root = args.report_root / args.server / "weekly"
    period_dir = weekly_root / args.period_key
    run_dir = period_dir / "runs" / run_id
    commands = command_plan(args, run_dir, weekly_root)
    if args.dry_run:
        print(json.dumps({"run_directory": str(run_dir), "commands": commands}, indent=2)); return 0

    preflight_path, preflight = collection_preflight(args)
    if not large_collection_authorized(args, preflight):
        print_large_collection_prompt(preflight_path, preflight)
        return 20

    (run_dir / "raw").mkdir(parents=True, exist_ok=False)
    shutil.copyfile(preflight_path, run_dir / "collection-preflight.json")
    ai_seed(run_dir / "ai-security-seed.json", args.ai_catalog_seed)
    diagnostics: list[dict] = []
    diagnostics_path = run_dir / "collection-diagnostics.json"
    try:
        progress("Brewing your JFrog Platform report. This usually takes 1 to 3 minutes, so this is a good time to grab a coffee.")
        progress("[1/5] Collecting Artifactory, Curation and Xray evidence")
        run(commands[0], True, diagnostics); run(commands[1], True, diagnostics); run(commands[2], True, diagnostics)
        enabled = selected_modules(args.modules)
        progress("[2/5] Collecting selected optional posture modules in parallel")
        optional = [("traffic", commands[3], False)]
        if "ai-security" in enabled:
            optional.append(("skill", commands[5], False))
        if "access" in enabled:
            optional.append(("access", commands[6], False))
        if "apptrust" in enabled:
            optional.append(("apptrust", commands[7], False))
        if "jas" in enabled:
            optional.append(("source-security", commands[8], False))
        if "runtime" in enabled:
            optional.append(("runtime", commands[9], False))
        optional_results = run_parallel([(command, required) for _, command, required in optional], diagnostics)
        outcome = {name: ok for (name, _command, _required), ok in zip(optional, optional_results)}
        traffic_ok = outcome["traffic"]
        skill_ok = outcome.get("skill", False)
        access_ok = outcome.get("access", False)
        apptrust_ok = outcome.get("apptrust", False)
        source_security_ok = outcome.get("source-security", False)
        runtime_ok = outcome.get("runtime", False)
        if traffic_ok:
            run(commands[4], True, diagnostics)
        else:
            shutil.copyfile(run_dir / "data.enriched.json", run_dir / "data.traffic.json")
        progress("[3/5] Merging selected current-state posture")
        ai_path = run_dir / "ai-security.json"
        if not ai_path.exists(): shutil.copyfile(run_dir / "ai-security-seed.json", ai_path)
        if "ai-security" in enabled and not skill_ok:
            value = json.loads(ai_path.read_text(encoding="utf-8")); value["status"] = "partial"
            value.setdefault("limitations", []).append("Skills security collection failed; see collection diagnostics.")
            ai_path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
        merge = commands[10]
        if "access" not in enabled or not access_ok:
            merge = [part for part in merge if part not in ("--access-governance-evidence", str(run_dir / "access-governance.json"))]
        if "apptrust" not in enabled or not apptrust_ok:
            merge = [part for part in merge if part not in ("--apptrust-evidence", str(run_dir / "apptrust.json"))]
        if "jas" not in enabled or not source_security_ok:
            merge = [part for part in merge if part not in ("--source-security-evidence", str(run_dir / "source-security.json"))]
        if "runtime" not in enabled or not runtime_ok:
            merge = [part for part in merge if part not in ("--runtime-evidence", str(run_dir / "runtime.json"))]
        run(merge, True, diagnostics)
        mark_period_completeness(run_dir / "data.current.json", args.period_completeness)
        progress("[4/5] Validating comparable week-over-week trends")
        run(commands[11], True, diagnostics)
        progress("[5/5] Rendering and validating the fixed report template")
        run(commands[12], True, diagnostics)
    finally:
        diagnostics_path.write_text(json.dumps(diagnostics, indent=2) + "\n", encoding="utf-8")
    report = json.loads((run_dir / "data.json").read_text(encoding="utf-8"))
    defects = validate_full_report(report)
    if report.get("schema_version") != "0.3" or not (run_dir / "report.html").stat().st_size or defects:
        detail = "; ".join(defects) if defects else "schema or rendered artifact invalid"
        raise RuntimeError(f"report validation failed: {detail}")
    period_dir.mkdir(parents=True, exist_ok=True)
    pointer = {"schema_version": "1.0", "period_key": args.period_key, "run_directory": str(run_dir),
               "promoted_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"), "validation_status": "passed"}
    (period_dir / "latest.json").write_text(json.dumps(pointer, indent=2) + "\n", encoding="utf-8")
    shutil.copyfile(run_dir / "data.json", period_dir / "data.json"); shutil.copyfile(run_dir / "report.html", period_dir / "report.html")
    progress("Report validated and promoted successfully.")
    print(run_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
