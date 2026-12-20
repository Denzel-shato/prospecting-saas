# Operations outreach pilot

Run from `pilot` in the existing virtual environment. This command uses the free Wikidata company adapter and bounded first-party website research. It writes local, unsent drafts without requesting Gmail credentials.

```bash
python -m vm1.outreach discover --research 40 --limit 10 --exclude vm1-data/contacted.txt
```

Put one previously contacted company domain per line in the private exclusion file. This file is optional. Without it previous campaigns are not automatically excluded. Exclusions run before company website requests. For a manually sourced list, add `--csv vm1-data/leads.csv` with headers `name,url`. This replaces Wikidata for that run.

The first campaign uses US local and professional services, with a preferred size of 10–100 people. This is an experimental segment. The campaign derives a separate profile from the service-business example, preserving the original policy. Look in the printed run directory under `outreach/index.json` for source status, the profile, ranked files and hold reasons. The research limit includes failures. A run may produce zero drafts. A repeated source query may return the same companies.

Candidates must qualify under the profile, have verified first-party friction evidence and a published business inbox. The shortlist takes priority scores of 70 or higher, or 50–69 with two distinct supported problems. Scores rank research leads only. The draft quotes a first-party excerpt and proposes a relevant implementation. A public inbox does not establish mailbox delivery or direct access to a named leader. Check the cited source for context, recency, ownership and accuracy. Review all quoted text and proposed improvements before approval.

## Review and prepare

1. Open each numbered JSON file. Read the evidence, scope and decision-maker details. Keep `scope_supports_floor` false unless you can justify a potential project of at least USD 1,500. This is your commercial judgement, independent of the buyer's budget. Set `evidence_confirmed_current` true only after checking the underlying page.
2. Edit the subject and body as needed. Keep the opt-out. Complete the blank `item.labels` fields using your actual contact and compliance checks, including the verified address, verification source and a yes for each confirmed check. Skip unverified prospects.
3. Follow [Gmail setup](GMAIL-DELIVERY-SETUP.md) for the local suppression ledger. Discovery checks the default ledger if present. Preparation requires an existing ledger. If using a custom location, supply `--suppression` to both commands and use the same ledger as the queue.
4. Prepare one numbered file for individual review, or list several together for batch review. Replace the paths, date and campaign ID below. Keep the campaign ID stable across runs. The default approval limit is five messages per run.

```bash
python -m vm1.outreach prepare runs/RUN_ID/outreach/001.json \
  --campaign services-january --due 2027-01-11T10:00:00+02:00 \
  --out vm1-data/january-review.json
python -m vm1.delivery_queue review vm1-data/january-review.json
```

Preparation refuses to overwrite a draft. Neither command grants approval or sends mail. Keep private data under the ignored runs and vm1-data directories. The separate delivery queue requires explicit approval and dispatch.

## Reading the pilot results

Each discovery run writes aggregate counts to `outreach/metrics.json`. To inspect an existing outreach run offline from the pilot directory, use the following command.

```bash
python -m vm1.pilot_metrics runs/RUN_ID
```

- Check the state first. A blocked discovery source with zero attempts has no measurable yield. A completed run with reachable websites but zero reviews is a valid result.
- Raw counts precede deduplication. Reachable, qualified, problem signal and published inbox counts are separate measurements across all researched companies. They can overlap. The first hold reason explains why a particular company did not reach a draft.
- Reviews per 100 researched uses the actual number of research attempts, including unreachable websites. Check review_cap_excluded before comparing runs with different limits. The figure is not a prediction of daily sends, replies or purchases.
- The current profile looks for contact and booking information early within the existing four-page secondary budget. Historical capacity issues, manual approval and website/inventory disconnects may appear as research_hints in the private index. Those hints never increase a score or qualify a draft. Check whether the issue persists and whether manual review is intentional. A fetch date does not establish when a statement was written.
- Scope checks prioritise questions about stated consequences and the number of workflows involved. The USD 1,500 floor remains a manual judgement. Validate recurrence, volumes, staff effort, financial impact and the buyer's ability to act. No project budget is inferred.

Older runs cannot reconstruct hints that were never collected. Keep private evidence and inboxes local. The aggregate metrics file omits identities and source text.
