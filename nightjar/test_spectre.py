import io
import json
import unittest
from unittest.mock import patch

from fastapi import HTTPException
import server
from test_server import example


class Spectre(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        saved = patch.object(server, "SPECTRE_KEY_FILE", Path(folder.name) / "unused")
        saved.start()
        self.addCleanup(saved.stop)

    @patch.dict("os.environ", {"GEMINI_API_KEY":"mock", "SPECTRE_MODEL":"gemini-2.5-flash-lite"})
    @patch("urllib.request.urlopen")
    def test_probe_recovers_from_legacy_404(self, send):
        from urllib.error import HTTPError
        send.side_effect = [HTTPError("test",404,"missing",{},None),
                            io.BytesIO(b'{"candidates":[{"content":{"parts":[{"text":"OK"}]}}]}')]
        result = server.test_spectre_key()
        self.assertEqual(result, {"connected": True, "model": "gemini-3.5-flash-lite"})
        self.assertEqual(send.call_count, 2)
        for call in send.call_args_list:
            self.assertTrue(call.args[0].full_url.endswith(":generateContent"))
            self.assertNotIn(b"workspace", call.args[0].data)

    @patch.dict("os.environ", {"SPECTRE_MODEL":""})
    @patch("urllib.request.urlopen")
    def test_discovers_alternate_and_excludes_audio(self, send):
        from urllib.error import HTTPError
        models=[dict(name="models/"+m, supportedGenerationMethods=["generateContent"])
                for m in ("gemini-3.5-flash-lite","gemini-3.5-flash-native-audio","gemini-3.8-flash")]
        send.side_effect = [HTTPError("test",404,"missing",{},None),
                            io.BytesIO(json.dumps({"models":models}).encode()),
                            io.BytesIO(b'{"candidates":[{"content":{"parts":[{"text":"Hi"}]}}]}')]
        self.assertEqual(server.gemini_text("mock",{}), {"answer":"Hi","model":"gemini-3.8-flash"})

    @patch("urllib.request.urlopen")
    def test_no_retry_for_quota_or_permissions(self, send):
        from urllib.error import HTTPError
        for code in (403,429):
            send.reset_mock()
            send.side_effect = HTTPError("test",code,"denied",{},None)
            with self.assertRaises(HTTPException) as exc:
                server.gemini_text("mock",{})
            self.assertEqual(exc.exception.status_code,code)
            self.assertEqual(send.call_count,1)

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
        self.assertEqual(result, {"answer": "Brief", "model": "gemini-test"})
        data = send.call_args.args[0].data.decode()
        for private in ("secret@example.org", "unpublished", "mock-key"):
            self.assertNotIn(private, data)
        payload = json.loads(json.loads(data)["contents"][0]["parts"][0]["text"])
        self.assertIn("opportunity", payload["context"]["selected"])

    @patch.dict("os.environ", {"GEMINI_API_KEY": "server-only"})
    @patch("urllib.request.urlopen")
    def test_live_one_use(self, send):
        send.return_value = io.BytesIO(b'{"name":"auth_tokens/temporary"}')
        data = server.live_token()
        self.assertEqual(data["token"], "auth_tokens/temporary")
        self.assertNotIn("server-only", str(data))
        req = send.call_args.args[0]
        self.assertEqual(json.loads(req.data), {"uses": 1})
        self.assertNotIn("server-only", req.full_url)

    @patch.dict("os.environ", {"GEMINI_API_KEY": ""})
    @patch("urllib.request.urlopen")
    def test_live_missing_key(self, send):
        with self.assertRaises(HTTPException):
            server.live_token()
        send.assert_not_called()

    @patch.dict("os.environ", {"GEMINI_API_KEY": "server-only"})
    @patch("urllib.request.urlopen")
    def test_live_quota(self, send):
        from urllib.error import HTTPError
        send.side_effect = HTTPError("test", 429, "quota", {}, None)
        with self.assertRaises(HTTPException) as exc:
            server.live_token()
        self.assertEqual(exc.exception.status_code, 429)

    @patch("server.connect", side_effect=AssertionError("No workspace access"))
    @patch("server.spectre_key", return_value="mock")
    @patch("server.gemini_text", return_value={"answer":"Test"})
    def test_general_follow_up(self, generate, key, connect):
        server.spectre({"scope":"general", "domain":"private.example",
                        "question":"tell me about the tv show",
                        "history":[{"question":"what do you think about rick and morty",
                                    "answer":"An animated science-fiction comedy."}]})
        prompt = generate.call_args.args[1]
        self.assertEqual([c["role"] for c in prompt["contents"]], ["user","model","user"])
        self.assertNotIn("private.example", json.dumps(prompt))
        self.assertIn("rick and morty", json.dumps(prompt))
        connect.assert_not_called()
