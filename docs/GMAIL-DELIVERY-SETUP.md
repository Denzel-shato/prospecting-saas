# Gmail API delivery setup — Denzel Shato

**Sender account:** `denzelshato.business@gmail.com`  
**Reply-To:** `hello@denzelshato.com`  
**Initial limits:** 10 messages per rolling 24 hours; 5 per explicit send run.  
**Status:** code implemented; OAuth setup and live delivery have not been completed.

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
8. The helper uses PKCE for the public Desktop client and writes the client ID and refresh token to `pilot/.env` with owner-only file permissions. It does not store a client secret. Never share or commit that file.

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

## Reply routing dependency

The From address will be `denzelshato.business@gmail.com`; the Reply-To will be `hello@denzelshato.com`. Until Namecheap Private Email expires, replies should still reach the current mailbox. Before expiry, configure and test free inbound forwarding for `hello@denzelshato.com` (e.g. Cloudflare Email Routing) to the Gmail account. This requires confirming that Cloudflare is authoritative for the domain's DNS and adding its required DNS records. Do not change MX records until forwarding is fully configured and tested.

## Sending boundary

OAuth setup does not send any email. There is no scheduler, bulk auto-send, or automatic approval. A human must explicitly approve the exact message or batch and invoke the send operation. Gmail sending limits and anti-abuse policies apply; the technical account quota is not a safe cold-outreach target. Increase limits only after observing delivery health, bounces, complaints and applicable legal requirements.

Official references:
- OAuth for Google APIs: https://developers.google.com/identity/protocols/oauth2
- Gmail send scope: https://developers.google.com/workspace/gmail/api/auth/scopes
- Gmail API send: https://developers.google.com/workspace/gmail/api/guides/sending
- Gmail sending limits and errors: https://developers.google.com/workspace/gmail/api/guides/handle-errors
