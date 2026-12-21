"""Regression tests for Spectre's locally persisted Gemini credentials."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import server

class SpectreKeySettingsTests(unittest.TestCase):
    def test_save_read_remove_and_never_return_secret(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "private" / "spectre-gemini.json"
            with patch.object(server, "SPECTRE_KEY_FILE", path), patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
                key = "AIza" + "A" * 35
                result = server.set_spectre_key({"api_key": key})
                self.assertEqual(result, {"configured": True, "saved": True})
                self.assertNotIn(key, json.dumps(result))
                self.assertEqual(server.spectre_key(), key)
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
                self.assertEqual(server.remove_spectre_key(), {"configured": False, "saved": False})
                self.assertFalse(path.exists())

    def test_environment_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(server, "SPECTRE_KEY_FILE", Path(tmp) / "missing.json"):
                with patch.dict(os.environ, {"GEMINI_API_KEY": "environment-key"}):
                    self.assertEqual(server.spectre_key(), "environment-key")
                    self.assertEqual(server.spectre_key_status(), {"configured": True, "saved": False})

if __name__ == "__main__":
    unittest.main()
