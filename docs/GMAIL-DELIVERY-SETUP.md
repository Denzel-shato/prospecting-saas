# Gmail API delivery setup — Denzel Shato

**Sender account:** `denzelshato.business@gmail.com`  
**Reply-To:** `hello@denzelshato.com`  
**Initial limits:** 10 messages per rolling 24 hours; 5 per explicit send run.  
**Status:** The owner confirmed OAuth, a separate Gmail test message and inbound Cloudflare forwarding. Queue tests use fake transports.

## Google Cloud setup

Use a dedicated Google Cloud project owned by the Gmail account above. Google now offers a **Personal** app audience mode for a single Google Account. Choose that mode when creating the OAuth app if it is offered in your Cloud Console; it is intended for one-person use and avoids the External/Testing seven-day refresh-token expiry. Personal mode is a one-time choice and only the account that created the project can authorize it.

Official guide: https://support.google.com/cloud/answer/15549945

1. Sign into Google Cloud Console as `denzelshato.business@gmail.com`.
2. Create a new project, e.g. `Denzel Prospecting Sender`.
3. Configure Google Auth Platform / OAuth audience as **Personal** for this one-user sender.
4. Enable the **Gmail API** for the project.
5. Create an OAuth client of type **Desktop app** and download its JSON file to the local machine. Do not commit it.
6. From the local repository, run:

   ```bash
   cd pilot
   python3 scripts/gmail_oauth_setup.py --client-json /absolute/path/to/client_secret_....json
   ```

7. The helper opens a browser and requests only `https://www.googleapis.com/auth/gmail.send`. Sign in as `denzelshato.business@gmail.com` and consent.
8. The helper uses PKCE for the public Desktop client and writes the client ID, available Desktop client secret and refresh token to `pilot/.env` with owner-only file permissions. Never share or commit that file.

If Personal mode is not offered, stop and ask before choosing External/Testing. Google documents that External apps in Testing have seven-day refresh-token expiry for Gmail scopes. Do not build a fragile sender around that mode.

## What the sender does

- Sends through the official Gmail API, not SMTP or a mailbox password.
- Requires an intact individual or batch approval snapshot.
- Checks the connected From address against the approved sender identity.
- Requires the approved Reply-To to equal `GMAIL_REPLY_TO`.
- Rechecks the suppression ledger immediately before each message.
- Uses a local SQLite ledger to block replay of an approval.
- Records Gmail message IDs and delivery outcomes.
- Stops on uncertain API outcomes; it never blindly retries a message that might already have been accepted.
- Starts at 10 sends per rolling 24 hours and 5 per run. These are conservative application limits, not Google guarantees.

## Existing Mac setup

From pilot, activate the existing virtual environment with `source .venv/bin/activate`. The helper and sender now load certifi automatically when installed, respecting explicit SSL certificate overrides. For an older .env missing the secret, use the matching Desktop JSON once. This preserves the refresh token and skips browser authorization.

```bash
python scripts/gmail_oauth_setup.py --sync-secret --client-json /path/to/your/desktop-client.json
```

## Scheduled queue

Run from pilot. The CLI reads GMAIL_ settings from .env. Shell settings take precedence. Keep drafts, the database and its suppression.jsonl sibling together under the ignored vm1-data directory. Use one database across runs. If you have existing opt-outs, bring the existing hash-chained suppression ledger here before reviewing any messages. Use init only for a genuinely new ledger. Never reset one to clear a failure.

```bash
python -m vm1.delivery_queue init
python -m vm1.delivery_queue review ../docs/gmail-queue-example.json
```

The example is fictional. For real drafts use a private copy, replace every field with verified information and set each clearance label based on actual human review. Use one item for individual mode or an array of items for batch mode. Keep a stable campaign_id. Specify due_at with an explicit UTC offset. Inspect the exact message, sender, recipient, Reply-To and time. Any change requires a fresh review hash. These hashes detect changes and do not authenticate operators. Use only on a trusted machine.

```bash
python -m vm1.delivery_queue approve vm1-data/draft.json --review-hash HASH_FROM_REVIEW --by Denzel
python -m vm1.delivery_queue list
python -m vm1.delivery_queue run JOB_ID
python -m vm1.delivery_queue cancel JOB_ID
python -m vm1.delivery_queue suppress recipient@example.com --reason opt_out
```

Review the private draft before approving it. Cancel and suppress are independent actions. Record replies requesting opt-out manually because the sender cannot read Gmail. A suppressed member blocks its whole batch at preflight.

The scheduled time is the earliest permitted dispatch. There is no background worker. Only adding `--send-approved` to run for a specific due job triggers delivery. Each run handles one whole approval. A pre-dispatch authentication error leaves the job queued. Inspect list and Gmail Sent after interruptions, partial results or uncertain outcomes. A running job after a crash stays on hold. Never recreate a campaign to bypass a hold. In-flight and uncertain attempts count toward the rolling cap. Acceptance by Gmail does not prove inbox delivery.

Official references:
- OAuth for Google APIs: https://developers.google.com/identity/protocols/oauth2
- Gmail send scope: https://developers.google.com/workspace/gmail/api/auth/scopes
- Gmail API send: https://developers.google.com/workspace/gmail/api/guides/sending
- Gmail sending limits and errors: https://developers.google.com/workspace/gmail/api/guides/handle-errors
