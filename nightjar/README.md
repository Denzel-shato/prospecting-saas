# ProspectR

Single-owner prospect review for the Phase 1 JSON format. This application does not send mail, verify inboxes, use AI APIs or modify the pilot ledgers. It is intended for use on your own computer only.

## Local SQLite edition

From the nightjar directory with Node 22 and Python 3.11+ installed, run the following once.

```sh
npm ci
npm run build
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Start with `.venv/bin/python server.py` and open http://127.0.0.1:8765 in a browser. Use Ctrl+C to stop. The server binds only to loopback and has no login. Never expose it publicly. No background worker runs.

Use Import prospects to open a local Phase 1 JSON file, preview it, then confirm. No sample contacts are bundled in the repository. The original batch, current drafts, review decisions and activity are stored in ~/.nightjar/workspace.sqlite3. Stop the server before copying the database for backup. The optional JSON snapshot is an export, not an import batch. Keep both private. To choose a different database, set NIGHTJAR_DB to its absolute path.

## Standalone edition

Open dist/index.html directly for browser-only use. To create a private, preloaded version locally, run `NIGHTJAR_PRIVATE_BATCH=/absolute/path/to/batch.json npm run build` and open dist/private/index.html. Keep that file private. A normal build clears dist. The standalone file uses browser storage associated with the file and browser profile. Moving it, clearing data or using private mode can lose changes. This storage is separate from SQLite. Use the server edition for durable local work.

## Workflow

Click any prospect to see the evidence and original source links. A, H and R shortlist, hold and reject. J and K switch prospects. E opens the draft. Shortlisting is a review decision only. Use Cmd/Ctrl+K to search. The research prompt includes imported domains, so check the list before sharing. New batches are checked against saved domains and emails. Historical outreach and opt-outs outside this workspace are not included.

## Development

Use npm run dev for the standalone UI. Use npm run build for type checking and a self-contained HTML build. Run `.venv/bin/python -m unittest test_server` to exercise SQLite in temporary directories. The frontend uses React, TypeScript, Lucide, Newsreader, Space Grotesk and IBM Plex Mono. Icons represent local workspace categories, not official company marks.


## Personalisation

Open Preferences via the profile, or use the star over the illustration to cycle scenes. Motion and the skippable introduction can be turned off. Specter is reserved for a future voice assistant. No microphone access or voice services are included. The original directory, storage keys, and database path are intentionally retained for compatibility. Downloaded files at different paths can have different browser storage.
