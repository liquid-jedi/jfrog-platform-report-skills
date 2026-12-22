# Unsupported assumptions and product-data gaps

- JFrog does not determine end-to-end DORA outcomes by itself; mappings are contributing
  influence unless customer CI/CD and incident data provide direct measurement.
- Repository names do not establish business criticality, environment, or ownership.
- Labor savings, incident avoidance, developer time, commercial terms and realization
  factors are customer assumptions, never observed JFrog facts. They are not requested
  by the default dashboard workflow.
- A blocked download is not automatically an avoided incident.
- Storage bytes do not establish cloud spend without customer unit rates and applicability.
- Vulnerability occurrence counts do not establish business risk without asset context.
- Xray impact-search coverage excludes assets outside SBOM-indexed/scanned scope;
  a report must disclose the exact CVE/XRAY ID or package used as the search input.
- Frogbot, AI Catalog active-consumption, and agentic-remediation realized-value
  evidence still require dedicated live collectors. Runtime live-image posture is now
  collected as a separately timestamped current-state snapshot; it is not reconstructed
  as historical weekly activity. AppTrust inventory and bounded release-governance
  evidence are collected through OneModel, but application-specific vulnerability
  attribution still requires a deterministic Xray-to-build relationship.
  Supported AI Catalog registries can provide governed model, MCP, skill, and plugin inventories, but registry
  presence alone does not prove use or realized value.
- External research remains outside the main dashboard. A companion value assessment
  may use it only as an explicitly selected assumption with sample, commissioning and
  applicability limitations disclosed.
- Unique requester identities can include service tokens and do not establish licensed
  developer population, team ownership, or human adoption without identity enrichment.
- AI repository inventory proves governed footprint, not model provenance, scanning,
  active consumption, or AI Catalog policy enforcement. Shadow AI detection currently
  covers model packages; it must not be described as shadow-skill or shadow-MCP detection.
- A current Open Metrics counter is not period activity. Downloads, uploads, failures,
  bytes, and cache-fs efficiency require same-period counter deltas or bounded logs.
- The documented cache-fs hit rate measures the binary-provider cache. It is not proof
  of remote-repository dependency cache effectiveness or avoided internet transfer.
- JAS policy configuration does not prove scanner execution. The optional source-code
  collector separately records commits whose scan date falls inside the report period.
  Its CVE, fix, SBOM, operational-risk, Secrets, IaC and SAST values apply only to
  returned source-scan results. Missing scanner fields remain unavailable. Binary and
  release lifecycle backlog, remediation age and Agentic Remediation outcomes still
  require dedicated sources.
- Xray violation occurrences must not be added to JAS actionable findings or Curation
  prevention counts as one combined risk-reduction total.
- AppTrust application-version Evidence records require a separate supported Evidence
  API collector. Their verification status is unavailable until that collector exists;
  an evidence-subject path is not proof that its underlying records were verified. The
  documented federated `ApplicationVersion.evidence` field was feature-probed on a
  supported test deployment and was absent from its OneModel schema, so the collector
  must preserve `unavailable` instead of falling back to a private UI endpoint.
- Runtime fixability is bounded to the configured top-risk image count. Images whose
  Docker manifest was deleted, belongs to an external registry, or is not indexed by
  Xray remain explicit enrichment failures. The resulting fixable count is not a
  whole-estate projection.
