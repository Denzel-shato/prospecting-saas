# Evidence comparison and diversified search

Use the existing pilot worktree on macOS or Linux. Preserve the original report, cached search responses and spending ledger in vm1-data/gemini-exa-20. This experiment does not touch Gmail or generate outreach.

## Compare before spending Exa credits

Run `python -m scripts.field_trial --compare` inside pilot. Supply a Gemini key from a free-tier project at the hidden prompt. This mode never requests an Exa key or makes an Exa call. Running without flags shows a local preview only.

The current version starts with seven synthetic cases per model. Both reviewers must correctly classify every control before any prior domains are reviewed. The next batches contain at most five businesses each. With 15 domains this costs two Gemini attempts if stopped at controls or eight for a complete fresh comparison before retries or repairs. Completed batches are reused. The new prompt requires fresh results once. Earlier comparison-refs reports remain untouched.

Both comparison and field reviews require a cited ongoing consequence. Historical harm followed by a successful fix cannot qualify on that basis. Inspect state, state_line and original_label in the rows to audit a downgrade. A pass on a company means no qualifying problem was identified in the supplied evidence. Passing synthetic controls alone does not establish real-world accuracy.

If a provider remains unavailable after retry, completed ratings stay cached. The comparison is marked incomplete, which blocks live searches. Run `python -m scripts.field_trial --offline` for the corrected cached scores without an API key. Missing responses are shown as unavailable. Use `--cached` only for the older numeric-reference format.

For a separate comparison with Gemini 3.6 Flash, run `python -m scripts.field_trial --compare --backup`. Matching Flash-Lite inputs reuse its existing response. The alternate run uses the same evidence and control rules and records the actual reviewer in comparison-current-backup.json. It never counts a 3.6 result as a 3.8 score. If that pair passes and you choose to run fresh searches with it, use `--live --backup`. Its field report is separate under phase2/gemini-3.6-flash. All runs share the existing request ledgers.

The first comparison requests one independent assessment each from Gemini 3.5 Flash-Lite and Gemini 3.8 Flash. Both see the same numbered evidence, including old report quotations and limited cached text from matching public URLs. They do not receive prior scores, each other's decisions or the control labels. Company names may appear in public text. Rows without evidence remain missing. Model availability and quotas depend on the account. This uses a separate Gemini ledger capped at 60 attempts for this phase. Repeated identical requests reuse successful local responses.

Use `python -m scripts.field_trial --cached` to read the original numeric-format control labels from matching local response files without network calls. These labels are diagnostic only. An empty result means the matching cache is unavailable. The corrected comparison uses new requests on its first run. It requires references such as L1 or NONE, so quantities cannot be confused with line IDs. Any field trial Gemini request interrupted by a timeout, disconnect or HTTP 502, 503 or 504 gets one delayed retry, counted against the Gemini attempt limit.

If the retry also fails temporarily during planning, shortlisting, page selection or buyer research, Flash-Lite gets one attempt. Independent ratings never switch models. All attempts count against the phase limit. A planning outage consumes no new Exa requests. A pending final round can resume from cached search results even after all 24 search attempts are used. An unresolved Exa charge still blocks the run.

When Gemini returns a malformed rating, the comparison lists the case ID, field and allowed range. It keeps valid rows and requests one correction batch per affected model using only the affected cases. The original and correction responses are cached separately. Rerun the same command in the same worktree without clearing the cache. Invalid corrections remain on hold. Unresolved controls block fresh searches. An affected model can require one additional Gemini request per malformed batch before transport retries, with zero Exa calls in comparison mode.

The seven synthetic controls cover three recurring operational failures, three negative examples and one development project. Passing requires identifying all three failures, no false problem calls on the other four, and recognizing the development project. Passing is a smoke test. A correct decision on a synthetic case cannot establish real-world lead quality. Inspect the saved reasoning on actual cases, especially disagreements. A prior problem call is a model prediction, not an independently verified outcome.

## Inspect or finish an interrupted round

Use `python -m scripts.field_trial --audit --backup` to list saved fetch outcomes and disputed ratings without keys or network calls. A read with no usable text means the page supplied no eligible passages. It does not prove absence of operational problems.

Use `python -m scripts.field_trial --resume --backup` to print the audit and finish only the pending round. Omit --backup for the primary reviewer. Comparison and Exa responses must already be cached. Missing Exa data stops before reserving an attempt. Public pages may be fetched again and new Gemini calls may be needed. No fresh markets are started. HTTP 429 pauses the run unless Gemini supplies a numeric retry delay of 90 seconds or less, in which case the first failure gets one delayed retry. The script never switches models on a 429.

## Run fresh research

After reviewing the comparison, run `python -m scripts.field_trial --live`. Fresh discovery requires both models to pass and explicit confirmation at the prompt. Each search uses Exa Lite and counts toward the same original 24-attempt allowance. With 18 previous requests the most this phase can attempt is six additional searches. No automatic price override or retry of uncertain charges is allowed. Keep the same folder on reruns.

Gemini selects sectors and niches, writes queries, picks businesses and chooses follow-up links. The host enforces different sector selections each round and four different target countries before repeating a country. These constraints apply to the search plan. They do not prove each business actually matches its intended market. Up to four new domains enter each round. Prior domains and entries in vm1-data/excluded.txt are suppressed. The target is 20 distinct businesses. An empty or weak result is recorded and the next market receives the outcome.

The verifier retrieves public HTML, applies access checks and assigns evidence numbers. The reviewers receive the same unranked bounded passages. Relevant text on long, blocked, PDF or JavaScript pages can be missed. Each claimed problem needs separate references to the failure and consequence, which can share a line. Both models must agree with overlapping evidence to advance. Conflicts remain visible. Without two scale references the status is scale_unknown. A scope_review still requires human assessment of repeat costs, buyer interest, available alternatives and value. Model-selected owners are checked against visible staff cards. Shared inboxes stay separate. No email address is deliverability verified.

See comparison-current.json and field-report.json in vm1-data/gemini-exa-20/phase2. The latter is checkpointed after each round. Rerunning after an interruption reuses a pending search and successful cached responses. The reports can contain public contact information. Keep provider files and reports private.

Run `python -m unittest tests.test_field_trial` for offline tests. Fixtures simulate external responses and are not production performance results.
