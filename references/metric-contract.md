# Metric contract

Every metric contains `id`, `label`, `classification`, `value`, `unit`, `sources`,
`formula`, `confidence`, and `data_gaps`.

Projected metrics also contain `projection` with baseline, assumptions,
applicability, adoption coverage, realization factor, value per unit, conservative,
expected, and optimistic scenarios, confidence level, and data gaps.

Financial totals use decimal arithmetic and configured currency. Benefit allocation uses
unique `benefit_keys`; duplicate keys are a validation failure. Customer value scenarios
may be shown without an investment basis. NPV, ROI, net benefit and payback are unavailable
when an approved investment basis is absent or its total is zero. When available, NPV
discounts annual net cash flows with the configured rate and payback is total first-year
investment divided by annual benefit.
