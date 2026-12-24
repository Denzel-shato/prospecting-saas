# ProspectR

Single-owner ProspectR workspace for research intake, prospect review, Stage 3 communication-draft import and explicitly confirmed outreach. Research and communication analysis run in the operator's chosen external AI conversation using Prompt Studio; the app itself does not call an AI API for those stages. The optional Gmail worker dispatches only explicitly confirmed jobs using the delivery and suppression ledgers.

## Local SQLite edition

From the nightjar directory with Node 22 and Python 3.11+ installed, run the following once.

```sh
npm ci
npm run build
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Start with `.venv/bin/python server.py` and open http://127.0.0.1:8765 in a browser. Use Ctrl+C to stop. The local server binds only to loopback; API actions require an owner session. Never expose the local edition publicly. This default command leaves the worker paused.

Use Import prospects to open a local Phase 1 JSON file, preview it, then confirm. No sample contacts are bundled in the repository. The original batch, current drafts, review decisions and activity are stored in ~/.nightjar/workspace.sqlite3. Stop the server before copying the database for backup. The SQLite snapshot is for export only. Keep both private. To choose a different database, set NIGHTJAR_DB to its absolute path.

## Standalone edition

Open dist/index.html directly for browser-only use. To create a private, preloaded version locally, run `NIGHTJAR_PRIVATE_BATCH=/absolute/path/to/batch.json npm run build` and open dist/private/index.html. Keep that file private. A normal build clears dist. The standalone file uses browser storage associated with the file and browser profile. Moving it, clearing data or using private mode can lose changes. This storage is separate from SQLite. Use the server edition for durable local work.

## Workflow

Click any prospect to see the evidence and original source links. A, H and R shortlist, hold and reject. J and K switch prospects. E opens the draft. Shortlisting is a review decision only. Use Cmd/Ctrl+K to search. The research prompt includes known workspace domains and previously imported contact history. It also includes delivery attempts, queued recipients and opt-outs when the delivery ledger is available. Review the list before sharing; email address sharing can be switched off. New batches are checked against saved domains and emails. Historical outreach outside the available records requires a separate history import.

## Research inbox (local server)

1. Restore a previous standalone snapshot in Preferences before importing new batches if you have existing review edits. Otherwise start with the original research JSON.
2. Add prior contacts from text or simple CSV containing only email and domain columns. Email entries match exactly ignoring case. Domain entries match the business domain and parent or child domains. Supply both to cover contact changes. Entries are append-only. Matching unsent prospects go on hold and lose approvals. Cancel matching pending jobs first. Use Outbox for opt-outs.
3. Open Prompt Studio → Discovery and select 1–50 prospects (default 50). The prompt refreshes known exclusions from local records and optionally includes exact email addresses. Copy it to your research provider. Download the resulting prospects-*.json. Import accepts up to 50 companies per file, and fewer when evidence is insufficient. The researcher may name one direct-contact top pick with a reason. This is a recommendation and requires human review.
4. Choose Find in Downloads or enable filename detection while the page is visible. Only the latest 30 matching names appear. File contents are read on selection. Drag and drop, file selection and pasted JSON work too. No cloud account, inbox access or background research calls are required by ProspectR.
5. Inspect the selection before importing. The server rechecks workspace domains, addresses and prior entries. With delivery enabled it checks attempted and queued pilot addresses and recorded opt-outs. These checks cannot identify unrelated aliases, missing historical records or unreported replies. Reused batch IDs are blocked. Use a fresh ID for remaining rows from a partial import. Imported rows start in review or hold.

6. **Stage 3 · Communication:** In Prompt Studio choose Communication and select existing eligible workspace prospects. Copy the complete prompt into a separate AI conversation with the discovery report, verification report and verified CSV when available. The AI must return one CSV row per selected prospect plus the review Markdown. The Markdown ends with a machine-readable manifest; upload both files in Research. ProspectR checks that the report's batch IDs, domains and row counts match the CSV before enabling import. Header-only CSVs are rejected. Held rows remain in the workspace; only ready drafts scoring 90+ are imported. A known contact/opt-out conflict skips only that prospect and is recorded in Activity; an unreadable delivery ledger fails closed. Stage 3 never sends. Editing an imported draft resets its communication review, so review it again before approval. Partial historical coverage must be disclosed and manually completed; it is not proof that an address is clear to contact.

Run the offline suite with .venv/bin/python -m unittest test_research test_delivery test_server from nightjar.

## Development

Use npm run dev for the standalone UI. Use npm run build for type checking and a self-contained HTML build. Run `.venv/bin/python -m unittest test_server` to exercise SQLite in temporary directories. The frontend uses React, TypeScript, Lucide, Newsreader, Space Grotesk and IBM Plex Mono. Icons represent local workspace categories, not official company marks.


## Personalisation

Open Preferences via the profile, or use the star over the illustration to cycle scenes. Motion and the skippable introduction can be turned off. Specter is reserved for a future voice assistant. No microphone access or voice services are included. The original directory, storage keys, and database path are intentionally retained for compatibility. Downloaded files at different paths can have different browser storage.

## Outbox

Shortlist a prospect to see its draft in Outbox. With Gmail delivery enabled, shortlisted unsent emails immediately appear in Ready to send. Use Send email for one, Send all for all currently listed emails, or select specific emails and click Send selected. The Shortlist page also supports sending all or selected prospects; the individual prospect's details has a Send email button. One confirmation approves the exact saved drafts and authorizes dispatch through Gmail. Confirm only after reviewing the messages, published addresses and sources, recipient eligibility, applicable outreach rules, prior contact and opt-outs. The server checks duplicates, suppression, draft integrity and available sending capacity before enqueuing. Each recipient gets a separate message. Sent records appear only after the Gmail API returns acceptance. Shortlisting alone never sends an email.

If the remaining daily capacity is smaller than the shortlist, Send next N explicitly selects the first N ready emails; the confirmation lists their addresses and subjects. Unsent emails remain ready. To choose a different subset, select the recipients first. A batch may be internally split into multiple jobs to respect the configured per-run limit. Existing pending approvals are still eligible for immediate sending. Advanced scheduling remains available below the Outbox, including its optional approval step for sending later. In manual mode, approve a draft before opening Gmail.

In manual mode, Open Gmail passes the recipient, subject and body through a browser URL to Gmail. This may appear in browser history. Check the active account, sender, reply settings and full message before pressing Send in Gmail. This manual flow has no automated suppression, history or quota checks. Discard stale Gmail drafts separately. After sending, Mark sent records your report and locks the local draft. There is no mailbox sync.

For a fresh standalone file, use Preferences → Restore previous review snapshot if earlier review edits are missing. Choose an export from the earlier review-only version with the same original batch. Restore before making changes. This importer does not accept outbox approvals. Keep snapshots private and retire the old file once migrated.

## Gmail delivery on a Mac

Use a separate worktree so the original pilot files stay in place. Run once from Terminal.

```sh
cd ~/Desktop/prospecting-saas &&
git fetch origin build/nightjar-workspace &&
git worktree add --detach ~/ProspectR FETCH_HEAD &&
bash ~/ProspectR/nightjar/start-mac.sh
```

Restart with the last line only. Use Node 22 and Python 3.11+. The script builds the UI locally, installs the local Python dependencies and starts the loopback server at http://127.0.0.1:8765. Ctrl+C pauses dispatch. The launcher reads the original ~/Desktop/prospecting-saas/pilot/.env and its delivery history. Set PROSPECTR_PILOT to choose another existing pilot directory. Do not run a second dispatcher or the pilot CLI concurrently.

For older OAuth setups, the launcher offers to read the matching Desktop client JSON in Downloads for this session. Alternatively use the sync helper in docs/GMAIL-DELIVERY-SETUP.md with the original .env path. Keep credentials private. The launcher checks configuration locally. Gmail authentication occurs at dispatch.

Only choose NEW if no existing delivery history or suppression file needs restoring. Restore existing files first. Record any opt-outs outside this ledger before scheduling. The Gmail scope cannot read replies. Do not reset the ledger to bypass a hold.

1. In the standalone workspace use Preferences → Export snapshot. In the empty local database use Preferences → Import standalone snapshot. Imports preserve research, edits, review stages and manual send records. Previous approvals and the activity timeline are not transferred. Do not keep sending from the old file.
2. Shortlist prospects and choose Send email, Send selected or Send all. Verify each address, contact route, prior outreach, jurisdiction and recipient type. Review the messages including the opt-out line and sender. The confirmation combines these human attestations with authorization to dispatch.
3. For the separate advanced scheduling workflow, use approved drafts and choose a local time. Pending batches are locked. Cancel the pending job before editing. Already running jobs cannot be cancelled. Gmail acceptance does not prove inbox delivery.
4. Keep the Mac awake and server running. Previously authorized jobs resume on restart. Jobs over 15 minutes late, over quota, suppressed or blocked before dispatch require review. Check Activity. Cancel blocked jobs and review again. Limits are at most five per batch and ten per rolling 24 hours, or lower configured limits.
5. For partial, uncertain or interrupted jobs, inspect Gmail Sent and the local delivery ledger. No automatic retry. Backup the workspace database, pilot delivery database and suppression ledger together with all writers stopped. Keep them private.

For direct startup after setup use .venv/bin/python server.py --enable-delivery with PROSPECTR_PILOT pointing at the original pilot data. Run .venv/bin/python -m unittest test_delivery test_server for offline checks.

## Conversations

Use the local server at http://127.0.0.1:8765. Sent or manually marked prospects appear automatically. The owner test and unsent drafts are excluded. Use Record manually for replies and delivery failures without connecting a mailbox. The default follow-up reminder is five calendar days after sending. Saving a follow-up only saves text. ProspectR does not send follow-ups. Set the pipeline stage manually.

Connect inbox is optional. Select denzelshato.business@gmail.com in Google consent. The existing Desktop OAuth client must allow the Gmail read-only scope. This grant permits mailbox-wide reading. ProspectR queries Gmail for senders matching tracked recipients, plus postmaster and mailer-daemon messages. It reads original message identifiers for thread matching. Only authorize this on a trusted personal Mac. The separate reader token is stored alongside the local workspace database in a file ending in .reader.json. Never share it. Disconnect removes that local token and stops polling. It preserves existing local conversation records and leaves Google account settings unchanged.

Use Sync now after connecting. Automatic checks run approximately every five minutes while the enabled server is running. Initial sync covers messages after recorded sends, then scans overlap by one day. Sent mail, drafts, spam and trash are excluded. A changed sender, alias, unusually formatted bounce or missing thread can cause missed or uncertain matches. Only same-sender mail linked by thread or message reference is labelled Reply. Possible replies require manual review. Automatic responses, possible opt-outs and delivery notices pause reminders too. Confirm opt-outs with Record opt-out. The app does not infer sales stages from messages.

The SQLite database retains message subjects and up to 6,000 text characters per matched response. Attachments are not saved. Some matching is performed locally on raw Gmail messages. Conversation text, private follow-up drafts and reader credentials are excluded from the standard research snapshot. Stop the server and back up the local databases securely to preserve conversations. Keep the server private. Run python -m unittest test_conversations from nightjar for the offline checks.

## Spectre

Start the local server, open **Preferences → Spectre · Gemini connection**, and save your Gemini API key once. It is stored at `~/.nightjar/spectre-gemini.json` with owner-only permissions, outside Git and the workspace database. The saved key takes precedence over `GEMINI_API_KEY`, which remains supported as a fallback. You can test, replace, or remove the saved key in Preferences. Restarting the app does not require re-entering it. SPECTRE_LIVE_MODEL overrides gemini-live-1. SPECTRE_MODEL selects the separate Gemini text model. Text defaults to gemini-3.5-flash-lite. On HTTP 404 ProspectR tries alternate Flash models. Test text chat makes a small generation request without workspace data and displays the model that answered. Keep secrets out of the frontend.

Choose **Ask Spectre** and tap the mic in Chrome. With Gemini Live selected, the server mints a single-use token and your browser streams audio to Google. Speak over playback to interrupt. The mic button stops the session, the speaker button only silences output, and minimizing keeps the microphone active. Use the red phone to close. The keyboard switches to text. Deselect Gemini for browser speech recognition and local lookup. Browser speech providers may process audio online.

Try “Brief me”, “Pull up [company]”, “What evidence do we have?”, “Who replied?” and “Open Outbox”. Live tools share requested results including contact information and company research with Gemini. Use local mode to read drafts or message contents. Gemini text analysis sends the question, current page, stage counts and either selected company research or up to twelve company/problem samples. Avoid sensitive questions and check answers against the original records. Spectre cannot approve, edit, schedule or send outreach.

General chat sends the current question and up to six recent general exchanges to Gemini. A workspace request, disabling Gemini or closing Spectre clears that context. Workspace analysis uses selected records or a limited sample. Routing uses keywords and record matches, so check ambiguous names.

## Phase 7 · Campaigns

In the local server edition, open Campaigns. Each imported research batch is one campaign. The four metrics open filtered conversation lists. Initial sends include manually marked sends. Reply rate counts distinct contacted companies with a recorded Reply, including manually recorded replies. Automatic replies, uncertain matches, delivery notices and opt-out flags alone do not count. The denominator includes bounces. A company may appear in multiple issue or follow-up categories. Pipeline stages show current manual selections.

Select a company to open Conversations. Postpone a reminder by 1, 3 or 7 days from its due time or now, whichever is later. Mark follow-up sent only after sending it yourself. This closes the reminder and leaves the original send intact. No follow-up email is sent by these controls. Incoming messages and non-Contacted stages pause reminders. When Gmail is disconnected, check the mailbox and opt-outs yourself. Refresh reloads saved results. Use Sync now in Conversations to query Gmail.

Ask Spectre “Open Campaigns” or “What is my reply rate?” for combined results across all batches. The local SQLite workspace stores reminder changes in the followups table. Back up the database with the app stopped. The research JSON export does not include conversation or reminder history.

<!-- Production Pages rebuild: verified research workflow. -->
