# Why the research pipeline has yet to demonstrate qualified prospects

20 December 2026 • Review of the [commercial scan](https://github.com/Denzel-shato/prospecting-saas/blob/bee3ec0b31f358e5be2777c69172b2a9dab87964/pilot/vm1/commercial_scan.py) and a separate [instrumented run](https://github.com/Denzel-shato/prospecting-saas/actions/runs/50635686674).

## Correcting the previous result

The [original run](https://github.com/Denzel-shato/prospecting-saas/actions/runs/50634487008) collected 268 archive rows. It screened 40 distinct domains, shortlisted 20 (17 model alone, three rules alone, zero agreement), and visited eight. Five visits failed. Three produced passages and all three were held. Twelve shortlisted sites never received a visit. Neither the text nor the reasons for those three holds survived in the logs. A new search cannot recover them.

**Zero advanced to priority review. The number commercially qualified is unknown.** A hold is a decision to defer a passage. A failed fetch means the system has no observation. Neither demonstrates that a company lacks a problem, a budget or a buyer. There was no buyer or financial assessment in that run. No inference about replies, Gmail, forwarding or deliverability follows from this test.

## Measured losses

The fresh run was **partial**. The fourth query failed and the search loop stopped. The logs do not identify the cause. The first three responses contained 3, 53 and 59 records before the per-query cap of 50. This left 103 rows. The job succeeded technically even though discovery was incomplete. The first-eight snapshot was never reached. Comparing the two runs as a before-and-after quality trend would be misleading.

| Stage | Previous completed search | Fresh partial search |
|---|---:|---:|
| Successful queries | 7/7 | 3/7 |
| Archive rows | 268 | 103 |
| Distinct domains screened | 40 | 40 |
| Model only / rule only / both | 17 / 3 / 0 | 4 / 1 / 0 |
| Shortlisted and visited | 8 of 20 | 5 of 5 |
| Failed visits | 5 of 8 | 4 of 5 |
| Live findings held | 3 of 3 | 1 of 1 |
| Priority review | 0 | 0 |
| Buyer economics | Unmeasured | Unmeasured |

Of 103 rows, two failed URL-component checks and two failed page-context checks. **97 of 99 eligible rows (98%) had archive capture years before 2024.** This counts rows, including potential duplicates. It cannot establish that 98% of companies or their problems were stale. Three of the four inaccessible URLs failed URL or DNS validation and one returned HTTP 404. All four were model-only. None could be evaluated for relevance. A larger model cannot supply the missing live evidence.

**The one readable site exposes a selection conflict.** The semantic path reviewed 5 of 55 eligible blocks (9%). Three stopped at analyst review, one at reviewer, one passed both. More than one evidence candidate survived filtering. The chosen source was a rule-based inventory disconnect. It failed reviewer agreement and the consequence check together. This is one held site, not two. The semantic finding did not get a separate consequence assessment. We cannot establish whether it described the same issue or would have passed. The other 50 blocks were outside the semantic budget. The separate rule path may have read them.

## What the model benchmark missed

The same [16 fictional examples](../pilot/vm1/research_eval.py) went through the prompts in isolation. These labels mean “worth investigating”. They do not certify commercial fit. These are development checks, with no independent holdout or live labels.

| Cumulative requirement | Positive examples retained | Negative examples advanced |
|---|---:|---:|
| Analyst and reviewer | 7/8 | 0/8 |
| Also recognise consequence | 5/8 | 0/8 |
| Also clear policy or capacity objection | 2/8 | 0/8 |

The first two prompts missed the stock disconnect. The consequence check lost booking and reconciliation. The alternative explanation check then lost dispatch, intake and returns. Reconciliation also triggered an objection. Only handoff and catalogue remained. The extra checks removed five investigation-worthy examples without reducing false alarms on these eight negatives. This is a mismatch between research triage and a stricter priority task. It cannot establish a 75% miss rate for real paying clients.

The most actionable example is a fictional dispatch team spending two hours every morning copying paper tickets into a billing portal. The model recognised a consequence and simultaneously treated the passage as possible policy or capacity. A reviewer should see both signals. The right follow-up is to verify avoidable time and available import options before assuming a custom project. A larger shortlist alone leaves this failure intact.

## Where the architecture changes the outcome

1. **Search defines the market.** [Discovery](../pilot/vm1/problem_search.py) takes the first 50 results per phrase from one web archive. Seven English phrases cover a limited set of public statements. A firm explaining an internal bottleneck in different words or on a page outside that index is invisible. Repeating this run can revisit the same companies. Capture age describes the index entry, not when an issue originated or ended.
2. **Domain selection loses alternatives.** [Shortlisting](../pilot/vm1/commercial_scan.py) sorts by four groups of keywords and recency within each query. It rotates queries, then marks a domain seen before either detector approves it. Other pages for that domain can disappear even if its first result fails. Agreement gets priority. Single-detector matches tie in traversal order. The visit cap therefore selects a biased sample. There is no buyer, scale or financial evidence in this ordering.
3. **Live checks use one URL.** [Page checks](../pilot/vm1/problem_first.py) require successful same-domain HTTPS HTML. The [fetcher](../pilot/vm1/fetch.py) also applies robots, network and response limits. A moved FAQ, transient error and genuine policy denial require different treatment. Even failures enter the visited list on resume. The commercial scan makes no second attempt on a different permitted page. A live finding may concern a different issue from the archived clue.
4. **Text selection loses context.** [Semantic review](../pilot/vm1/semantic_review.py) accepts only eligible first-party blocks of 45–400 characters without an @ sign, then reads at most five. [Rule hints](../pilot/vm1/operations.py) have separate exceptions. A workflow, consequence and frequency described in adjacent paragraphs may never be seen together. The final choice uses one highest keyword-ranked excerpt. Multiple findings can be overlapping representations of one passage.
5. **The same model has several vetoes.** A rule or model can open research. Prioritisation then requires analyst and reviewer agreement, an actual consequence and no policy or capacity objection. These prompts use the same model in fresh contexts. They are correlated judgements. A rule hit can still be vetoed. A clear disconnect can merit investigating even if the company has never published its cost. Conversely, a delay alone may be ordinary policy. The topic and cheaper option come from a keyword lookup, with intake as fallback. They are hypotheses.
6. **Commercial review is separate.** [The worksheet](../pilot/vm1/scope_review.py) includes held research findings too. The reviewer must document the current issue, buyer, justification for custom work, evidence basis and five cost inputs. Monthly net benefit is avoidable hours × hourly cost plus avoidable errors × cost per error less ongoing expense. At $125/month the one-year total just covers $1,500, assuming no overlap or ramp-up. It says nothing about willingness to buy. The scan always returns unknown budget and unverified fit. It does not establish a reachable decision-maker or check whether a standard connector would solve the problem.

## Controlled failure reproductions

[Tests](../pilot/tests/test_scan_diagnosis.py) isolate these mechanisms from inference variability. The first two are deliberately recorded as expected failures until fixed.

| Change to a fictional example | Observed effect |
|---|---|
| Reverse the order of a neutral query and a query containing the same domain's explicit inventory disconnect, with the model always declining | No shortlist becomes one rule match |
| Prefix that disconnect with “We charge a fixed price.” | The word “fixed” triggers the historical exclusion |
| Append a contact address to a qualifying reconciliation paragraph, or repeat the paragraph until longer than 400 characters | One eligible semantic block becomes zero in each case |

These prove possible misses. The live aggregates cannot tell us how often these particular defects cost a real opportunity.

## What to change first

1. **Run a paired acquisition test.** Keep the scorer fixed. Compare 40 domains from this archive with 40 from current first-party sources in the same industries and markets. Match time and request budgets, deduplicate across sources, exclude prior contacts and log the sampling order. Use a known positive set separately to test recovery. Record the source, query, capture date, live URL, outcome and exact evidence privately. Compare unique reachable businesses and human-confirmed recurring problems per hour. Treat this as a pilot, then replicate on fresh companies.
2. **Give each business a small evidence file.** Rank URLs across queries before deduplication. Retain up to three relevant permitted pages per business, preserving a total fetch cap. For a missing page, try an allowed current FAQ or support link. Respect robots restrictions, rate limits and domain checks. Track transient failures for a bounded retry. Keep the exact quotations and dates for the mechanism, consequence, frequency, and evidence it may already be solved. Preserve context around ambiguous words and redact contact details separately.
3. **Measure the misses.** Have a reviewer label reachable businesses without seeing model decisions, including rejected and held examples. Separate current problem, recurring consequence, possible automation, cheaper remedy, buyer access and financial evidence. Give unknown its own state. Compare rules alone, the current model and multi-page review on the same frozen pages. Report counts and disagreements, precision among promotions and recall among reviewed positives. Never count unavailable pages as true negatives. Reserve new examples for the final evaluation.
4. **Use two distinct queues.** A verified disconnect with unknown impact belongs in research. Require documented impact, a credible buyer route, a plausible custom solution and human approval before outreach. Keep projected benefit, actual buyer budget and replies separate. Measure approved unique opportunities per hour and per day, then replies and booked conversations per delivered message. Count each company once. A daily goal of 100 requires at least 100 new reachable businesses even with perfect downstream yield. The current 40-domain experiment cannot test that capacity.

Start with acquisition and recovery. If fresh reachable pages still contain few confirmed problems, change source selection. If human reviewers find good opportunities that the scanner misses, improve extraction and judgement against those examples. If good problems rarely justify paid work, change the target segment. Delay model upgrades and volume increases until the comparison isolates their value.

## Reproduction and limits

Follow the [model setup](COMMERCIAL-RESEARCH.md) and run from pilot on a suitable CPU host.

```bash
python -m unittest tests.test_commercial_scan tests.test_scan_diagnosis
python -m vm1.scan_diagnosis --gguf vm1-data/model.gguf
```

The diagnostic command repeats public searches without a campaign exclusion list and prints aggregate results plus fictional controls. It never sends messages. Search results change. In ordinary commercial scans, supply the private exclusion list on every run and keep the private report. The new summary includes counts for input rows (including carried rows), domain eligibility, selected routes (including pending cases), this run's fetch outcomes, passage coverage and joint hold reasons. Totals across checkpoints can double-count pending work. The [offline suite](https://github.com/Denzel-shato/prospecting-saas/actions/runs/50635953761) ran 836 tests with two expected failures.

The [earlier Linux CPU benchmark](https://github.com/Denzel-shato/prospecting-saas/actions/runs/50608505359) measured about 1.8 GiB peak inference memory for 1.5B, exceeding the 1 GB VM. The smaller model flagged four of eight negative controls. Neither result measures performance on the 4 GB Mac. No infrastructure purchase is warranted by this diagnosis.
