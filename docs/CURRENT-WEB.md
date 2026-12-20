# Current web discovery

Two optional paths use the same bounded live verifier. Neither path uses Arquivo.pt, sender credentials or a paid search API. The original command with no source flags is unchanged. Use Python 3.11+ from pilot. Keep private inputs and reports under ignored vm1-data. Provide previously contacted and suppressed domains in excluded.txt, one per line.

## Standalone search

```bash
python -m vm1.live_research --web --exclude vm1-data/excluded.txt --limit 12 --out vm1-data/web-01.json
python -m vm1.live_research --web --continue-from vm1-data/web-01.json --exclude vm1-data/excluded.txt --out vm1-data/web-02.json
```

The first command uses [Mwmbl anonymous search](https://developer.mwmbl.org/) and the existing polite fetcher. A fresh run issues up to 12 fixed public queries, at least 1.2 seconds apart. No company list, notes, exclusion file or API key is sent to the index. Observe [provider quotas](https://developer.mwmbl.org/terms/), shared per IP. A blocked response ends search for that run and saves partial results. Respect the provider's limits before continuing. Continue only if queries or pending sites remain. The checkpoint tracks completed web queries independently from the archive.

The strong route requires both a first-person statement and an operational clue. The exploratory route allows a bounded visit to a promising store or order page even if the snippet omits the problem. Counts reflect returned records, matching URLs, eligible domains, attempted pages and research findings separately. A search time is not a publication date. A new search run can rediscover old content.

## Assisted current search

```bash
python -m vm1.web_discovery
python -m vm1.live_research --current-only --current vm1-data/current.csv --exclude vm1-data/excluded.txt --limit 12 --out vm1-data/assisted-01.json
```

The first command prints a reusable research brief for someone with access to a web search engine. The second checks the supplied business URLs. Use --web with --current instead of --current-only to mix both paths. This is an assisted source, not autonomous discovery. No hosted search subscription is bundled.

The CSV requires url. Optional name, query, reviewed_on and review_state provide provenance and ordering. Investigate, Recheck source and Lower priority order the research queue. Hold excludes that domain across providers and carries forward through the checkpoint. Manual observations, buyer notes and commercial labels cannot become live evidence. Recheck the original page and any additional source. Prior contacts outside the supplied exclusion list are unknown.

The verifier admits a small set of sales terms paths only for explicit first-person stock discrepancies. Those pages are excluded from model promotion and buyer extraction. A policy alone never proves financial loss, frequency, buyer interest or a need for custom software. The normal [review worksheet](LIVE-RESEARCH.md) still requires human input.

## What the tests measured

| Search trial | Raw hits | Strong URLs | Exploratory URLs | Domains visited | Live findings |
|---|---:|---:|---:|---:|---:|
| [Strict](https://github.com/Denzel-shato/prospecting-saas/actions/runs/50641351410) | 147 | 2 | 0 | 1 | 0 |
| [Expanded](https://github.com/Denzel-shato/prospecting-saas/actions/runs/50641502916) | 147 | 2 | 10 | 3 | 0 |

Both trials completed 12 queries. The sets overlap. The expanded run retrieved five pages across two reachable businesses. There is no demonstrated automatic lead yield. Keep this source experimental.

Separate assisted searches produced a private list of 13 businesses. One was held. In a replay using selected inventory-related lines from public page extracts, 12 of the 12 remaining examples triggered review, six solely from sales terms. This is an extraction check on deliberately selected examples. It does not measure live fetch success, discovery precision, real customer interest or approval. No private list or prospect details were uploaded to the repository.
