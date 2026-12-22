# Software supply chain outcome metrics

Use only metrics supported by explicit period boundaries and repeatable sources.

## Supported now

- prevention rate: blocked Curation decisions divided by evaluated decisions
- Xray critical/high intake and week-over-week movement
- repository indexing coverage
- fix-available share when verified fix-version evidence is present
- active-watch policy coverage
- credential posture and rotation exposure
- capability adoption and data-availability coverage

These are effectiveness or operating-posture metrics. They are not financial value by themselves.

## Conditional metrics

- MTTR may be reported only from the supported JFrog Vulnerability Metrics surface for a verified resource scope, or from complete lifecycle timestamps that define both detection and remediation. Preserve severity and resource scope.
- remediation throughput may be reported when new and remediated findings are both available for the same scope and period.
- customer ROI may be calculated only from an approved economic profile. JFrog activity can support adoption or coverage factors where the metric contract explicitly allows it.

## Unsupported attribution

- MTTD is unavailable unless a supported source provides both the vulnerability's first-known time and the customer's detection time. Scan time alone is not MTTD.
- A blocked package request is not an avoided breach.
- A vulnerability finding multiplied by a generic breach cost is not a defensible threat benefit.
- JFrog alone does not determine end-to-end DORA performance.

Label proxy metrics as proxies. Never rename scan latency, finding age, or remediation queue age as MTTD or MTTR.
