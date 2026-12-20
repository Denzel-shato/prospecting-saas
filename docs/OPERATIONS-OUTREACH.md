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

## Start from a problem statement

Use this separate research command to screen a CSV of public search results before spending the website research budget. This manual import complements the automated search below. Search for phrases such as `"our website is not linked" "inventory" availability` or `"we cannot return all calls" "requests"`. Keep the original HTTPS source and enough context to see historical or resolved statements. Put the CSV in the ignored vm1-data folder. Use columns `url,excerpt,company_id`. The last column is optional. Assign the same ID to known aliases of one company. To exclude all known aliases include the previously contacted domain in the CSV with that ID.

```bash
python -m vm1.problem_first vm1-data/results.csv --out vm1-data/screen.json
python -m vm1.problem_first vm1-data/results.csv --exclude vm1-data/contacted.txt --verify 10 --out vm1-data/research.json
```

The first command stays offline. The second checks up to ten ranked source pages. Only a matching first-party statement allows further checks of the homepage and a linked contact page. A blocked page, changed claim or external redirect cannot produce a confirmed research record. One representative page is checked per company. Use a fresh output filename for each run.

The initial patterns cover inventory disconnects and overloaded intake. Consequence words affect ordering only. Results may be outside the service-business profile. Confirm the issue still exists, decision-maker access, prior outreach, suppression, recurring cost and likely scope independently. The output contains no approval or delivery instructions and cannot be submitted as a campaign.

## Automatic problem search

From pilot, run the following command with a new output path.

```bash
python -m vm1.problem_first --search --verify 10 --out vm1-data/automatic.json
```

This searches [Arquivo.pt](https://github.com/arquivo/pwa-technologies/wiki/Arquivo.pt-API) for seven specific inventory and customer intake phrases. No CSV or API key is required. Each query requests up to 50 archived results. One transient network failure per run gets a single retry after ten seconds. HTTP errors are never retried. An unresolved failure stops further searches and exits nonzero after saving any partial results. Check queries for failures before interpreting a zero count. Archive coverage is incomplete and geographically uneven.

Omit --verify to screen archive snippets without visiting business sites. With verification, the command checks the original HTTPS pages, records the source timestamp separately from the current fetch time, and only researches matching pages further. Use --exclude with your prior domains. Automatic results deduplicate domains only. Review aliases, publication dates, geography, opt-outs and commercial fit manually. Even a matching page may describe a past issue. No draft, approval, scheduling or delivery runs here.

## Live directory comparison

From pilot, run the following with a fresh private output filename.

```bash
python -m vm1.market_scan --limit 12 --out vm1-data/markets-01.json
```

The command samples Open Brewery DB and Wikidata (CC0) across Australia, Canada, the UK and the US. Directory classifications and locations are leads requiring confirmation. Results are grouped by source, market and sector. The sampling order cycles through available combinations. If one provider fails the other can continue. Check sources for missing groups before comparing counts. Use --offset 1 for the next directory page, and --exclude vm1-data/contacted.txt to skip prior domains. Pagination may overlap.

The scan inspects the homepage and up to two operational pages before looking for leadership and contact information. A review requires evidence on the company site. No draft is created. Review the original page for dates, temporary problems, whether a workaround is intentional, commercial impact and credible scope above USD 1,500.

Both problem-first and directory research distinguish leadership, generic contact routes and explicitly published business addresses. The direct flag requires an attributed name and role and a matching company email in the same short block. It does not verify mailbox delivery, current authority or consent. The scanner never constructs addresses. Only the private output contains contact details. Check suppression and earlier campaigns before any outreach.

For a private comparison pass --manual vm1-data/baseline.json. The historical checkpoint can be represented as `{"contacted":100,"replies":1}`. That reports a reply rate only. Add researched and reviews counts only when they use matching selection criteria and include unsuccessful attempts. The review rate difference is automated minus manual, expressed as a fraction. A null value means no comparable denominator. No reply prediction is made.
