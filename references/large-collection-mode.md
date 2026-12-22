# Large collection mode

The canonical weekly runner performs a read-only volume preflight before creating a
report run. It estimates the scale of Curation audit events, Xray violation
occurrences, Artifactory repository inventory and active Access-token inventory.

Normal workloads continue automatically. A workload is considered large when any
configured row, page or estimated raw-storage threshold is exceeded. The runner then
stops before full pagination and returns exit code `20`, a saved preflight plan and an
acknowledgement fingerprint.

The agent must show the user:

- exact rows and estimated API pages for each triggering source;
- estimated raw storage and a rough collection-time range;
- possible sustained read load, network, disk and memory use;
- that an interrupted or incomplete pagination run is never promoted;
- that raw event count does not translate into an agent-token estimate because raw
  pages remain on disk and are not inserted into model context;
- that exact token usage and completion time cannot be guaranteed in advance.

Offer `Full collection` and `Cancel`. Do not infer acknowledgement from an earlier
confirmation. Full collection is authorized only when the user explicitly selects it,
and the runner receives the matching plan path and fingerprint:

```text
--collection-mode full --preflight-plan <plan.json> --large-collection-ack <fingerprint>
```

The fingerprint is bound to the server, period and observed workload counts. Never
reuse it for another instance or reporting period.

For locally supplied Artifactory logs, disclose file sizes before parsing. Files over
1 GiB or an aggregate input over 2 GiB require the same explicit Full collection
acknowledgement. Local log processing is streaming input but currently retains
period-matched normalized rows for aggregation, so memory can exceed input size.
