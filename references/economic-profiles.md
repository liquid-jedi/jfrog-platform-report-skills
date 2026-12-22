# Economic profiles for the companion value assessment

This reference is not part of the main weekly-dashboard questionnaire. The main Skill
shows neither customer financial projections nor the external TEI financial model.
Customer value projections, external research and ROI belong in the separate
`jfrog-platform-value-assessment` workflow.

The main dashboard does not resolve, load or apply an economic profile. It does not
request subscription price, contract details, labor rates or risk assumptions from the
report operator. Customer-specific value, ROI, NPV and payback require the companion
workflow and an approved investment basis.

The bundled Forrester TEI study is retained only as a companion-workflow research input.
Its five-customer interview basis is not a statistically representative customer
benchmark. If used, it must be presented as commissioned external research, never as a
customer result, industry average or proof of platform effectiveness.

## Resolution and storage

Precedence is `--economic-profile`, `JFROG_REPORT_ECONOMIC_PROFILE`, then the
per-instance default:

`~/.config/jfrog-platform-value-report/instances/<server>/economic-profile.json`

On Windows the default root is `%APPDATA%\JFrog\PlatformValueReport`. The companion
value-assessment run preserves `economic-profile.snapshot.json` beside its inputs and
outputs. The main weekly dashboard run copies neither a benchmark context nor a customer
economic profile into the report archive. The profile may contain
commercially sensitive information; the save helper uses mode `0600` on POSIX systems.

## Modes

- `customer`: every value per unit is supplied and approved by the customer. An
  investment basis is optional.
- `tei_assisted`: selected values per unit come from an explicitly cited external
  methodology. Customer baselines, adoption coverage, realization and approval are
  still required. The main dashboard does not import or display this methodology.

The deterministic formula is:

`baseline units × value per unit × adoption coverage × realization factor × (1 - risk adjustment) × scenario factor`

Every benefit model needs a unique `benefit_key`; duplicates are rejected to prevent
double counting. A non-USD TEI-assisted profile also needs an explicit USD conversion
rate, as-of date and source. Weekly JFrog findings are never automatically annualized
or treated as avoided vulnerabilities.

Read [economic profile inputs](economic-profile-inputs.md) before drafting a
customer model. Benefit models may
cover threat expected-loss reduction, remediation productivity, developer
productivity, tool consolidation and platform operations efficiency, but only with
approved, non-overlapping inputs. Platform activity can support an adoption or
coverage assumption; it does not prove cash savings or an avoided incident.

If an authorized business owner later provides an investment basis, use SaaS-neutral
fields such as annual subscription, customer operating labor, enablement, services and
training. Legacy field names remain accepted for compatibility. Do not ask the
administrator running the report to disclose or guess commercial terms.

## Approval workflow

When a user requests customer financial modeling, explain every input and its owner,
then collect the inputs into a draft,
show the full profile for review, and obtain explicit approval before setting
`status` to `customer_approved`. Validate and save it with:

```text
python3 scripts/save_economic_profile.py --server <server> --input <draft.json>
```

Replacing an existing profile requires `--replace`. Invalid or mismatched approved
profiles fail the report run instead of silently falling back to a benchmark.
