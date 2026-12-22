---
name: jfrog-repository-risk-detail
description: >-
  Create a focused weekly Xray scan-status snapshot for the repositories most affected
  in a validated JFrog Platform report, or for repository names selected by the user.
  Use after the primary weekly dashboard completes. Do not use for estate-wide scans.
---

# JFrog Repository Risk Detail

Run this companion only after a validated `jfrog-platform-report` weekly archive exists.
It must not increase the primary report's normal collection scope.

## Selection

Offer one choice:

- Top 10 affected repositories from the validated report.
- User-provided repository names.
- Skip the companion analysis.

Use `scripts/collect_repository_scan_snapshots.py`. Never query more than 25 repositories
in one invocation. Treat each repository independently so one failure does not discard
successful snapshots.

After collection, use `scripts/apply_repository_scan_evidence.py` to attach the companion
evidence to a copy of the validated `data.json`, then render that copy with the normal
fixed template. Never modify the primary run's raw evidence or claim the companion was
part of the original collection.

## Interpretation

Repository status counts are current artifact inventory grouped as completed, failed,
pending, scanning, or not scanned. A weekly delta is a net change in status inventory,
not the number of scan executions. The first snapshot establishes a baseline and has no
trend.

Preserve raw responses beside the companion output, store one weekly snapshot per
repository, and never substitute a missing status with zero.

## Local Artifactory logs

When the user supplies logs downloaded from Administration > Monitoring > Artifactory
Logs, run `scripts/analyze_artifactory_logs.py`. Accept access and request logs, including
gzip files. Present aggregates as a complete week only when parsed timestamps span both
requested period boundaries. The normalizer intentionally excludes IP addresses, tokens,
request headers, artifact paths, and raw log lines.

Attach normalized log evidence with `scripts/apply_artifactory_log_evidence.py` and render
the resulting report copy with the normal fixed template. Partial local log coverage must
remain visibly partial.
