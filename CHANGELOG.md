# Release notes

All notable production releases are documented here. Prerelease builds remain isolated
from the stable installation path until their changes are promoted to `main`.

## 1.7.0 - 2026-12-22

Version 1.7.0 promotes the modular reporting work previously tested in the 1.7.0 nightly
channel. It expands optional product coverage while preserving the deterministic,
read-only and missing-data contracts of the stable Skill.

### Added

- Capability discovery before report selection, with persisted per-instance profiles.
- Declarative report profiles for repeatable section, collector, repository and project scope.
- Collection preflight for high-volume sources, including explicit user acknowledgement
  before a potentially long full Curation collection.
- Runtime Security collection with complete page reconciliation, archived snapshot trends
  and bounded fixability enrichment for the highest-risk running images.
- JFrog Advanced Security source scan collection for period commits and supported scanner
  results.
- Repository scan status snapshots and a companion repository risk detail Skill for
  bounded follow-up analysis.
- Local Artifactory access and request log analysis for customers that export Cloud logs.
- Source capability, collection and coverage metadata so partial results remain visible.

### Improved

- AppTrust uses portable one-application detail queries and keeps unavailable Evidence
  verification distinct from a genuine zero.
- Weekly trend construction uses validated archives and rejects incomparable snapshots.
- Period labels correctly show cross-month ranges.
- Economic projections and external TEI claims are excluded from the main dashboard.
- Optional collectors are feature-detected, so missing products do not fail the report.
- Public examples, documentation and tests use only synthetic instance data.

### Compatibility

- Existing unpinned APM installations can upgrade with `apm update`.
- Artifactory-only reporting remains supported.
- macOS, Linux and Windows WSL remain supported with Python 3.11 or later.
- Missing permissions, licenses or APIs continue to render as unavailable, never as zero.

### Validation

- Fixture-based coverage includes Artifactory-only, optional product, partial API,
  pagination, high-volume preflight, profile, trend and same-day rerun paths.
- No automated test requires access to a production JFrog environment.
