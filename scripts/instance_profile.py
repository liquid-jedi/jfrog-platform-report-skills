#!/usr/bin/env python3
"""Propose, save and display per-instance report preferences and capabilities."""

from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from economic_profile import default_profile_path


ALWAYS = ["executive", "trend", "recommendations", "evidence"]
PRODUCT_ORDER = ["curation", "artifactory", "xray", "apptrust", "ai-security", "access", "jas", "runtime"]
SELECTABLE = set(ALWAYS + PRODUCT_ORDER)
USABLE = {"available", "partial", "feature_detect_during_collection"}


def config_root(environment=None) -> Path:
    env = environment or os.environ
    if env.get("JFROG_REPORT_CONFIG"):
        return Path(env["JFROG_REPORT_CONFIG"]).expanduser().parent
    if env.get("XDG_CONFIG_HOME"):
        return Path(env["XDG_CONFIG_HOME"]).expanduser() / "jfrog-platform-value-report"
    if os.name == "nt" and env.get("APPDATA"):
        return Path(env["APPDATA"]) / "JFrog" / "PlatformValueReport"
    return Path.home() / ".config" / "jfrog-platform-value-report"


def profile_path(server: str, environment=None) -> Path:
    slug = re.sub(r"[^A-Za-z0-9._-]", "-", server)
    return config_root(environment) / "instances" / slug / "report-profile.json"


def propose(server: str, discovery: dict, timezone_name: str, report_root: str) -> dict:
    capabilities = discovery.get("capabilities") or {}
    products = [name for name in PRODUCT_ORDER if (capabilities.get(name) or {}).get("status") in USABLE]
    selected = ALWAYS[:1] + [name for name in products if name != "artifactory"]
    if "artifactory" in products:
        selected.insert(1, "artifactory")
    selected += ALWAYS[1:]
    economic_path = default_profile_path(server)
    economic = None
    if economic_path.is_file():
        economic = json.loads(economic_path.read_text(encoding="utf-8"))
    return {
        "schema_version": "1.0", "server_id": server,
        "updated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "timezone": timezone_name, "report_root": report_root,
        "dashboard_preset": "full_available_platform", "default_sections": selected,
        "capabilities_verified_at": discovery.get("verified_at"), "capabilities": capabilities,
        "large_collection_policy": "ask",
        "economic_model": {
            "status": (economic or {}).get("status", "not_configured"),
            "mode": (economic or {}).get("mode", "platform_effectiveness"),
            "path": str(economic_path),
        },
    }


def validate(value: dict, server: str) -> None:
    if value.get("schema_version") != "1.0" or value.get("server_id") != server:
        raise ValueError("profile schema or server does not match")
    sections = value.get("default_sections")
    if not isinstance(sections, list) or not sections or set(sections) - SELECTABLE:
        raise ValueError("profile has invalid default_sections")
    if value.get("large_collection_policy") not in {"ask"}:
        raise ValueError("large_collection_policy must be ask")


def summary(value: dict) -> dict:
    return {
        "server_id": value["server_id"], "timezone": value["timezone"],
        "report_root": value["report_root"], "dashboard_preset": value["dashboard_preset"],
        "default_sections": value["default_sections"],
        "capabilities_verified_at": value.get("capabilities_verified_at"),
        "capabilities": {key: row.get("status") for key, row in (value.get("capabilities") or {}).items()},
        "economic_model": value.get("economic_model"),
        "large_collection_policy": value.get("large_collection_policy"),
        "prompt": "Use this saved profile, customize this run, edit the profile, or refresh capability discovery?",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Manage a saved JFrog report instance profile")
    parser.add_argument("--server", required=True); parser.add_argument("--discovery", type=Path)
    parser.add_argument("--timezone", default="UTC"); parser.add_argument("--report-root", default="~/jfrog-platform-reports")
    parser.add_argument("--save", action="store_true"); parser.add_argument("--replace", action="store_true")
    args = parser.parse_args()
    path = profile_path(args.server)
    if args.discovery:
        value = propose(args.server, json.loads(args.discovery.read_text(encoding="utf-8")),
                        args.timezone, args.report_root)
        validate(value, args.server)
        if args.save:
            if path.exists() and not args.replace:
                raise SystemExit(f"refusing to replace existing profile without --replace: {path}")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
            if os.name != "nt": path.chmod(0o600)
        print(json.dumps({"profile_path": str(path), "saved": args.save, "profile": summary(value)}, indent=2))
        return 0
    if not path.is_file():
        print(json.dumps({"profile_path": str(path), "status": "not_configured"}, indent=2)); return 2
    value = json.loads(path.read_text(encoding="utf-8")); validate(value, args.server)
    print(json.dumps({"profile_path": str(path), "status": "configured", "profile": summary(value)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
