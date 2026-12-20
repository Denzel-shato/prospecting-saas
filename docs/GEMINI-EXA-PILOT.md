# Gemini and Exa research trial

From pilot, use Python 3.11 or newer on macOS or Linux. Preview with `python -m scripts.gemini_exa`. The separate opt-in experiment uses keyed providers. The default VM1 discovery guard and mail tools remain unchanged.

For a live run use a Gemini free-tier project and at least $0.10 in unused Exa credits. The script cannot check billing or balances. Run `python -m scripts.gemini_exa --live` and enter keys at the hidden Terminal prompts. Keys are used for this process only. No Gmail setup is needed. To suppress prior companies, put one domain per line in vm1-data/excluded.txt before starting.

Gemini 3.5 Flash-Lite chooses searches, directs follow-up and evaluates cached public text. Exa Lite supplies up to ten results per search. Python ties citations to returned IDs, verifies quotes on public HTML with the existing fetcher and applies exclusions. Gemini reviews matching candidates again for contradictory evidence, alternatives and buyer access. Model requests include public page excerpts and research context. Do not supply private customer data.

Four rounds target five companies each. The local ledger allows up to 60 Gemini attempts and 24 Exa Lite attempts across reruns of the same trial directory. At $0.004 per search that reserves up to $0.096. Provider pricing and actual billing are external. An unexpected or absent price stops future calls after that response. A timeout reserves an attempt. An unresolved Exa request blocks an identical retry. A 429 can indicate quota or rate limits. After a Gemini rate limit, repeat the command when quota returns. Unchanged successful provider requests use cached responses. Live HTML is checked again.

Keep vm1-data/gemini-exa-20 private. Its report.json includes outcomes, questions, evidence and reported cost. usage.json records attempted requests. Other JSON files cache provider output. Reruns of completed reports return without an API call. Removing or changing the directory resets the local spending counter. Only the summary and usage are needed for diagnostics.

A quote match establishes that text is present. It does not establish purchasing intent, mailbox delivery or a project budget. No outreach is authorized. Assess the pilot against three compelling opportunities out of twenty and report any shortfall.
