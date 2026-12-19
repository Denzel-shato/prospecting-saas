# Milestone 6 — discovery scale and daily campaign capacity

**Status:** implementation ready for automated validation. This milestone adds an evidence-based way to plan the prospecting funnel toward 100 sendable prospects/day. It does not claim the current free sources can supply that volume.

## Why this is not simply "add more directories"

The source audit already evaluated a number of apparent shortcuts. Several have no documented automated access or have terms that conflict with unsolicited prospecting; others require keys, paid services, bulk downloads, or cannot produce a first-party company website. Those are not added to the zero-dollar system.

Existing source options remain:
- `wikidata_companies`: broad, worldwide/US company-class discovery; incomplete and often low precision.
- `wikidata`: narrower software-company discovery.
- `drupal_org`: bounded directory API for Drupal/web agencies, not a general local-business source.
- `pickanagency`: three bounded requests with either legacy or complementary query profile; the complementary profile remains an unmeasured hypothesis.
- `openstreetmap`: opt-in only after the operator reads and acknowledges the public-instance terms; US coverage and ODbL attribution apply.
- `manual_csv` / `directory_seed`: useful supplemental input, explicitly excluded from autonomous-discovery counts.

No provider has been granted new access, no paid/keyed API has been enabled, and no source is treated as a qualification signal. Each company still passes first-party research and the selected ICP.

## Daily capacity planner

New module: `vm1.scale.daily_capacity_plan`.

The report now includes a funnel for a target of **100 sendable prospects/day**, using only human-confirmed labels:
1. Commercial target fit.
2. Buyer access confirmed.
3. Public business contact route confirmed.
4. Email address independently verified.
5. Jurisdiction review cleared.
6. Recipient type review cleared.

Every stage is conditional on the prior stage passing. The report shows positive counts, labeled denominators and observed conditional rates. Unknown or blank fields are excluded, not treated as negative.

A planning projection is emitted only when every stage has at least 30 labeled observations and a non-zero observed rate. This is a minimum data gate, not a statistical guarantee. Otherwise the report says that a defensible daily throughput estimate is not available.

The projection estimates assessed companies required to support the target under the observed labeled funnel. It is not a send promise, reply forecast, nor a substitute for individual/batch approval, suppression checks, sender readiness, or legal review.

## Human review CSV additions

- `contact_route_confirmed`: y/n after a public business route has actually been reviewed.
- `email_verified`: y/n only after the exact business address is independently verified.
- `jurisdiction_cleared`: y/n after applicable outreach requirements are reviewed.
- `recipient_type_cleared`: y/n after confirming the recipient category is eligible.

These are labels only. The engine still does not harvest, infer, or send email addresses.

## Operating recipe

For a bounded 100-company assessment experiment, explicitly set the target and backfill ceiling rather than silently changing the default:

```bash
cd pilot
python3 -m vm1 run --icp icp/<approved-policy>.json \
  --sources <permitted-sources> \
  --max-candidates 100 --max-research 150 \
  --out runs
```

This can require a substantial number of first-party HTTP requests and may take a long time. Start with a smaller run, review its source yield and human labels, then increase the batch deliberately. A 100-assessed-company batch is not 100 qualified, contactable or approved emails.

## What must be measured before scaling sends

- Unique first-party domains per discovery request and per source.
- Homepage reachability, robots refusals and fetch failures.
- Human-confirmed commercial fit and problem/solution fit.
- Buyer access, exact public contact route and email verification.
- Jurisdiction and recipient-type clearance.
- Approval, send, opt-out, bounce, reply, meeting, proposal and won-project outcomes once sending is separately implemented and approved.

Do not use the current P1–P4 triage score or fictional test data as a proxy for these rates.

## Boundaries unchanged

US$0 initial infrastructure/API spend; free keyless sources only; no LinkedIn automation; no email harvesting or guessing; no automated sending; no UK/EU sending without recorded legal review; no new sender or mailbox integration; no bypassing robots, rate limits, terms or suppression controls.
