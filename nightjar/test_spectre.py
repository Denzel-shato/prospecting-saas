import io
import json
import unittest
from unittest.mock import patch

from fastapi import HTTPException
import server
from test_server import example


class Spectre(unittest.TestCase):
    @patch.dict("os.environ", {"GEMINI_API_KEY": "", "SPECTRE_MODEL": ""})
    @patch("urllib.request.urlopen")
    def test_disabled_by_default(self, send):
        with self.assertRaises(HTTPException) as exc:
            server.spectre({"question": "What's next?"})
        self.assertEqual(exc.exception.status_code, 503)
        send.assert_not_called()

    @patch.dict("os.environ", {"GEMINI_API_KEY": "mock-key", "SPECTRE_MODEL": "gemini-test"})
    @patch("server.connect")
    @patch("server.snapshot")
    @patch("urllib.request.urlopen")
    def test_selected_scope(self, send, snapshot, connect):
        row = example()["items"][0]
        row.update(contact={"email": "secret@example.org"}, draft={"body": "unpublished"})
        snapshot.return_value = dict(edits={}, batches=[dict(items=[row])])
        send.return_value = io.BytesIO(b'{"candidates":[{"content":{"parts":[{"text":"Brief"}]}}]}')
        result = server.spectre(dict(domain=row["domain"], question="What is the risk?"))
        self.assertEqual(result, {"answer": "Brief"})
        data = send.call_args.args[0].data.decode()
        for private in ("secret@example.org", "unpublished", "mock-key"):
            self.assertNotIn(private, data)
        payload = json.loads(json.loads(data)["contents"][0]["parts"][0]["text"])
        self.assertIn("opportunity", payload["context"]["selected"])
