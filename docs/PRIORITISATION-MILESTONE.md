# Milestone 5 — explainable campaign prioritisation

**Status:** implementation ready for automated validation. This milestone ranks researched companies for human outreach review. It does not decide who gets emailed and does not predict replies.

## Separate ranking from qualification

Each researched company receives a `prioritisation` object, separate from its existing qualification score, tier, company type and disposition.

The deterministic 0–100 triage score is composed of:

| Factor | Maximum | Basis |
|---|---:|---|
| ICP qualification | 40 | Existing strong / possible / weak tier |
| Operational problem evidence | 25 | Existing separately scored first-party friction tier |
| Potential project scope | 15 | Evidence-backed scope hypothesis from Milestone 4 |
| Decision-maker visibility | 15 | Named, attributable leader and role class on a first-party page |
| Evidence coverage | 5 | Number of distinct first-party source pages with assertable evidence |
| **Total** | **100** | Human-review triage only |

Bands: P1 >=70, P2 >=50, P3 >=25, otherwise P4. These are initial deterministic review bands, not calibrated commercial thresholds. The reasons array explains each awarded component. No missing value is converted into a negative reply or purchase signal.

## What is deliberately not scored

- Reply likelihood: `not_predicted`, probability `null`. We need actual outreach outcomes and a representative sample before calibration.
- Evidence recency: `not_scored`. Current fetched timestamps are not publication dates and cannot establish how recently a problem began.
- Commercial target fit: `unverified`. The seller's $1,500 target floor does not reveal a prospect's budget.
- Urgency, financial impact, willingness to buy, or project value.
- Direct contactability: a publicly named person is not the same as a verified business email or a confirmed route to that person.

## Outreach outcome feedback loop

The human review CSV now supports:

- `outreach_status`: `replied`, `no_reply`, `not_contacted`.
- `positive_reply`: `y` or `n`.
- `meeting_booked`, `proposal_requested`, `project_won`: `y` or `n`.
- Earlier commercial review fields including confirmed problem, solution fit, target fit and human-supplied project value band.

Leave unknown fields blank. Enter results only after the corresponding action or conversation actually occurs. The report shows counts and rates only over explicitly labeled denominators; an unlabeled record is not treated as a no-reply or failed opportunity.

The future reply model must be trained and evaluated on actual campaign history, with holdout evaluation and calibration checks. Do not turn these deterministic bands into probability claims.

## Operational boundary

This milestone does not send messages, collect email addresses, create contact guesses, use paid APIs, or add infrastructure. Human review remains required before any outreach.
