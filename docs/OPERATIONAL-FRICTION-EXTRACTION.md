# Prospecting engine milestone — explicit operational friction signals

**Branch:** `build/prospecting-system-engine-v1`  
**Scope:** first conservative research-quality increment  
**Spend:** $0; no external requests; no email sending.

## What changed

- Added `pilot/vm1/operations.py` to detect a small set of explicit first-party operational-friction statements:
  - manual data handling / continued spreadsheet tracking;
  - systems that explicitly do not sync, integrate, connect or share data;
  - stated operational delays, backlogs, missed appointments/orders or bottlenecks.
- Integrated these records into the existing universal evidence extraction path as `signal:operational_friction`.
- Added the claim to the universal fact registry so it can be referenced by a future ICP policy.
- Every result uses the shared evidence model: source URL, fetched timestamp, short verbatim excerpt, source-supported level and an explicit limitation note.
- Added regression tests for positive examples, testimonial/editorial/documentation exclusions, generic marketing copy, resolved issues, determinism and score neutrality.
- Added this branch to the existing offline GitHub Actions workflow so the full VM1 test suite runs on pushes.

## Deliberate conservative boundaries

These are *research leads*, not confirmed buying intent, willingness to pay, financial loss or a complete diagnosis. Generic statements such as "we streamline workflows" and product capability descriptions do not qualify. Testimonials, client sections, navigation/footer, editorial, documentation, legal, careers and work pages are excluded.

The new signal has **zero qualification weight**. It cannot promote a company or alter an existing score. That is intentional: weights must be calibrated against human-labelled live results, not chosen because a signal sounds commercially attractive.

Absence of these phrases is not evidence that a business has no operational friction. Public websites rarely disclose internal problems, so this detector is expected to have limited recall.

## Validation status

GitHub Actions run [50510789990](https://github.com/Denzel-shato/prospecting-saas/actions/runs/50510789990) passed: **707 offline tests**; all three illustrative ICP policies validated; fictional offline pipeline and fictional directory-seed ingestion passed. Synthetic regression tests demonstrate code behaviour only; they do not establish live prospect precision or recall.

## Next work

1. Add policy-level problem-fit criteria that require corroborated, first-party evidence and remain separate from company identity/size/geography.
2. Extend research coverage to pages that expose customer workflows and operations without treating feature presence as pain.
3. Add human review labels for each operational signal and measure precision/recall on a permitted live sample.
4. Expand target-market discovery beyond the previous developer-agency ICP; use the service-business and ecommerce policies as compatibility examples, not as validated campaigns.
5. Keep sending disabled while research and qualification quality are evaluated.
