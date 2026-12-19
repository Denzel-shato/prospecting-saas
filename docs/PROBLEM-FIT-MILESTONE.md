# Milestone 2 — separate operational problem-fit dimension

**Status:** implemented for review; experimental, not calibrated for live prospect decisions.

## Why this exists

Company identity and operational problem fit are different questions:

- Identity: is this the kind of business the campaign targets?
- Problem fit: does first-party evidence show an operational friction category that plausibly maps to one of the seller's configured services?

A business can be an excellent ICP match and have no publicly disclosed operational friction. Conversely, a company may disclose a problem but be the wrong buyer, market, size or business type.

## Implementation

- `pilot/vm1/problem_fit.py` computes a separate, policy-configured dimension.
- `pilot/vm1/policy.py` accepts an optional `problem_fit` section. Supported categories and solution paths are allow-listed; duplicate categories, unknown values and invalid thresholds fail policy validation.
- `pilot/vm1/score.py` attaches the result to `ScoreResult.problem_fit` and a separate explainable criterion. It does **not** change the ordinary qualification total, tier, company type or disposition.
- `pilot/icp/ai-automation-service-businesses.json` demonstrates the configuration. Its weights and thresholds are explicitly illustrative placeholders, not calibrated values.
- No evidence yields `unknown`, not a negative score. Repeated evidence for one category scores once. Multiple distinct categories can accumulate up to the configured cap.

## Initial category-to-solution mapping

| Publicly stated friction | Plausible solution path |
|---|---|
| Manual data handling / spreadsheet tracking | Workflow automation |
| Systems do not sync / integrate | System integration |
| Explicit operational delays / backlog / bottleneck | Custom operations software |

The mapping is a hypothesis for human review, not a diagnosis or claim that the seller can necessarily solve the company's exact process without discovery.

## Score interpretation

- `unknown`: no configured friction category was evidenced; this is not evidence of healthy operations.
- `limited_signal`: one or more categories were found, below the possible-signal threshold.
- `possible_signal`: the configured possible threshold was reached.
- `strong_signal`: the configured strong threshold was reached.

These labels describe evidence coverage only. They do not imply buying intent, urgency, financial loss, budget, authority, project scope or a US$1,500–US$10,000+ project value.

## Safety and calibration

- Only assertable evidence levels count.
- Every matched category retains the evidence IDs, and the evidence record retains the first-party source URL, timestamp and excerpt.
- Unknown categories and unknown solution paths are rejected at policy load.
- Problem-fit scores are separate from company qualification and cannot compensate for weak identity or poor ICP fit.
- Weights are provisional. Before using them to rank live prospects, label a permitted sample manually, measure precision by category, inspect false positives and adjust thresholds.
- Email sending remains disabled in this milestone.

## Validation

Run the standard offline suite from `pilot/`:

    python3 -m unittest discover -s tests -t .
    python3 -m vm1 validate-icp icp/ai-automation-service-businesses.json

The tests cover unknown/no-signal behaviour, distinct categories, duplicate evidence, mapping, invalid policy configuration, separate explainability and the invariant that problem-fit never changes the company qualification result.
