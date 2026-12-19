# Milestone 3 — multi-industry candidate discovery

**Status:** implementation ready for review after CI. This milestone broadens the discovery funnel; it does not claim that every returned company is a qualified prospect.

## What changed

A new free, keyless source is available:

```bash
python3 -m vm1 run --icp icp/ai-automation-service-businesses.json \
  --sources wikidata_companies --max-candidates 40
```

Use `--worldwide` only where the selected policy and geography rules support it; otherwise the existing US-scoped default applies. The adapter is also available alongside other sources:

```bash
python3 -m vm1 run --icp icp/ai-automation-service-businesses.json \
  --sources wikidata_companies,wikidata,drupal_org --max-candidates 40
```

- `wikidata` remains the existing narrow software-company source.
- `wikidata_companies` uses Wikidata's general company class (Q783794), opening discovery to companies in sectors such as logistics, retail, healthcare, distribution and professional services where records exist.
- The source class and geography identifiers are checked against their English labels before discovery. If a class identifier resolves unexpectedly, the adapter fails closed.
- Candidate records retain Wikidata item IDs, source URLs, retrieval timestamps and CC0 attribution.
- Reported employee counts and descriptions remain discovery-record hints, not first-party qualification evidence.
- The source uses bounded, sequential keyless requests; it does not add a paid API, scraping of private directories, or email extraction.

## Existing first-party assessment remains mandatory

A broad company-class match is only a route into research. It does not establish:
- that the business is active or a viable buyer;
- that it operates in the selected ICP's geography or size band;
- that it has a problem the seller can solve;
- that a named decision-maker is reachable;
- that a project is worth US$1,500, US$10,000 or any other amount.

Every candidate still goes through the existing safe website fetch, evidence extraction, policy qualification, problem-fit scoring and human-review gates. Directory or Wikidata descriptions do not become first-party proof.

## Industry coverage: what is and is not done

This milestone expands the source's universe, rather than pretending to have solved industry classification. The existing evidence vocabulary already has first-party signals for storefronts, local services, healthcare practices, home services and professional services. Logistics/distribution and more granular verticals still need dedicated first-party detectors and labeled evaluation before they can be confidently classified.

No sector should be treated as a priority merely because a Wikidata record mentions it. Future work should add vertical-specific ICP policies and measure first-party evidence precision by vertical.

## Commercial opportunity discipline

Operational friction and project-value hypotheses remain distinct. Public evidence can support a problem hypothesis and a plausible service mapping; it cannot prove the prospect's budget, urgency, losses or willingness to buy. The system must not generate a dollar estimate unless it is explicitly marked as an internal, assumption-based scope hypothesis for human review.

## Validation and limitations

- Offline tests use fictional records and validate adapter behavior only.
- A successful CI run does not establish live source yield or industry precision.
- Wikidata coverage may be sparse, incomplete, stale or skewed toward larger/older companies.
- Respect public query-service limits and stop on errors/rate limiting. No parallel scraping or retries of rate-limit failures.
- The zero-cost and no-email-sending constraints remain unchanged.
