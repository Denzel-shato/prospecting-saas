# Multi-page prospect research

This opt-in research path builds a private review file. It has no campaign, approval or delivery step. Run from pilot with Python 3.11 or later. The default rules path uses the standard library and the existing keyless sources. The optional model uses the [local setup](COMMERCIAL-RESEARCH.md).

## First run

Keep inputs and results under ignored vm1-data. Supply previous contacts and suppressions as one domain per line in excluded.txt. The code does not know which companies you previously contacted outside this repository.

```bash
python -m vm1.live_research --limit 12 --pages 3 --exclude vm1-data/excluded.txt --out vm1-data/research-01.json
python -m vm1.scope_review vm1-data/research-01.json --out vm1-data/review-01.json
```

Add --gguf vm1-data/model.gguf for model review of up to 12 ranked passages per business. Without a model, every finding requires manual review. No absent judgement counts as a negative. Add --current vm1-data/current.csv for URLs from recent searches. Use --current-only to skip automatic providers and park unrelated queued rows. The required column is url. Optional name, query and excerpt help with provenance or ranking. Example data is fictional.

```csv
url,name,query,excerpt
https://pine.example/faq,Pine,stock visibility,Check our inventory before ordering
https://pine.example/ordering,Pine,ordering,Our website is not linked with our inventory
```

The current list is a user-supplied input, with no assertion about content freshness. Automatic inputs are Open Brewery DB (US), Wikidata (bookshops) and Arquivo.pt (seven problem queries). These sources have different selection biases. The system rotates providers and ranks pages within a business. Search excerpts never supply live evidence.

## Resume a partial run

```bash
python -m vm1.live_research --continue-from vm1-data/research-01.json --offset 1 --exclude vm1-data/excluded.txt --out vm1-data/research-02.json
```

A partial provider response saves the report and exits nonzero. Respect any rate limits before resuming. New runs use pending rows, skip completed archive queries, reapply exclusions and avoid previously attempted domains. Offset changes directory pages. Use a fresh run to revisit transient site failures. Each report contains only this run's findings. Keep earlier reports for review. This checkpoint is written at the end of a run. There is no recovery from a killed process. Use trusted local inputs only.

## How to review a business

1. Check attempts and origins. The default budget is three page attempts per domain including failed pages, plus underlying robots and redirect requests. A missing URL may lead to the homepage and a relevant linked FAQ. Denials and rate limits end the attempt. Scripts are not executed. An unreadable site has unknown relevance.
2. Check every finding against its exact URL, block and fetch time. Adjacent text is separate. Check for temporary events, policies and solved problems. Automated rules scan eligible text even if the model budget is exhausted. Each model assessment is independent of the other passages, using the same model. Disagreement is visible. Nearby resolution language holds priority. An impact word alone proves no loss.
3. Priority means human review first. Needs-evidence cases remain accessible, including model disagreements. The worksheet selects one primary finding per domain. Read the rest of the private report before deciding. Published contact details are unverified. No mailbox delivery test occurs.
4. Record dated support for a current recurring problem, buyer access, custom-work justification and economics. Compare a native integration against custom work. Use [scope review](COMMERCIAL-RESEARCH.md) only when you can support the inputs. Budget remains unknown. Never infer willingness to spend from estimated savings.

## Evaluation

The paired baseline uses the original first-page rule hints on the same first response. The new count includes eligible rule findings across the page budget. This measures the combined effect of extraction changes and additional pages. It does not compare model quality, hold request count constant or prove that leads are commercially viable.

[First live experiment](https://github.com/Denzel-shato/prospecting-saas/actions/runs/50638228154) used an initial implementation with 24 domains, 12 each from Open Brewery DB and the archive. Twelve were readable, including one recovery. Both paths found one research case. The archive stopped after three queries. The runner correctly reported an incomplete run. No campaign exclusions were available. Only counts were retained.

[Second live experiment](https://github.com/Denzel-shato/prospecting-saas/actions/runs/50638657736) used ranked discovery and offset zero. Of 250 eligible domains, 12 were attempted, four from each provider. Eight were readable, including one recovery. Both approaches found one case from the archive, with no published direct buyer email identified. Three of seven archive queries completed again. The runs may overlap. No model ran in either live test. There is no demonstrated live increase in lead yield. The [full offline suite](https://github.com/Denzel-shato/prospecting-saas/actions/runs/50638725810) passed 848 tests.

A separate local replay of ten selected public web extracts found one site with the first-page rule and two with the revised rules. These were cached, incomplete texts reconstructed as paragraphs. The sample was deliberately selected around inventory and order issues. Do not treat that result as a conversion estimate. The 16 fictional examples are development controls used during tuning. Independent commercial labels and a representative holdout are still needed.

Run the focused tests with `python -m unittest tests.test_live_research tests.test_scan_diagnosis tests.test_commercial_scan tests.test_problem_first tests.test_problem_search`.
