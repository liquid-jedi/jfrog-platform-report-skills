# Economic profile inputs

The default report answers platform effectiveness and value realization without a
financial profile. Customer value projections are deterministic scenarios, not values
inferred from weekly JFrog activity. Formal ROI is optional and is calculated only when
an authorized business owner supplies an investment basis.

## Investment basis, optional

Do not ask the report operator for contract or subscription pricing. If Finance or a
nominated value owner supplies an approved investment basis separately, the profile
can record these SaaS-neutral costs in the selected currency:

- one-time external enablement cost
- one-time internal enablement labor
- annual subscription cost
- annual professional services cost
- annual customer platform-operations labor
- annual training and change-management cost

These are the investment denominator. If they are absent, annual benefit scenarios may
still be shown, while ROI, NPV, net benefit and payback remain unavailable.

## Benefit models

Each enabled benefit needs a unique `benefit_key` so the same outcome cannot be counted twice.

| Model | Defensible baseline | Value per unit | Important boundary |
|---|---|---|---|
| Threat expected-loss reduction | Customer risk register: annual event frequency and loss magnitude, or an approved annual expected-loss baseline | Customer risk model | A blocked package or vulnerability is not an avoided incident. Platform evidence may support coverage or control-effectiveness assumptions, never incident impact by itself. |
| Remediation productivity | Customer-approved remediation cases or hours | Loaded engineering/security labor rate | Do not count the same hours again as developer productivity. |
| Developer onboarding and productivity | Affected developers and approved hours saved | Loaded developer labor rate | Observed package requests may support adoption coverage, but do not prove time saved. |
| Tool consolidation | Retired tool contracts and displaced operating effort | Approved contract/labor value | Count only committed retirements, not overlapping feature availability. |
| Platform operations efficiency | Approved manual hours avoided in repository, policy, credential or release operations | Loaded platform labor rate | Automation activity is supporting evidence, not proof of labor savings. |

## Input classifications

- `customer_provided`: approved costs, baselines, labor rates, risk-register inputs and realization assumptions.
- `platform_derived`: deterministic counts or ratios from JFrog data. These can support baselines or coverage only when the metric contract permits it.
- `tei_assisted`: an explicitly selected unit value from the bundled TEI study. Customer baseline, coverage, realization and approval remain mandatory. Costs are needed only for formal ROI.
- `unavailable`: no defensible input exists. The model stays out of customer ROI.

## Threat impact model

Threat impact belongs in ROI only when the customer supplies an approved expected-loss model. A suitable model is:

`annual expected loss baseline × attributable control coverage × realization factor × scenario factor`

The expected-loss baseline may itself be calculated by the customer's risk function as event frequency multiplied by loss magnitude. The report must not derive it from CVE counts, blocked requests, severity, or a generic breach-cost statistic.

## Approval ownership

A platform administrator can prepare a draft with known technical facts and does not
need access to commercial terms. Finance or the customer's nominated value owner must
approve monetary values and any investment basis. Security or enterprise risk must
approve threat-frequency and loss assumptions. Only a profile with
`status: customer_approved` produces projected customer values.
