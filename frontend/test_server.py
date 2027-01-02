import json
import os
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

import server


class BackendTests(unittest.TestCase):
    @patch.object(server, "load_api_key", return_value="test-key")
    def test_openai_request_uses_readme_defaults(self, _load_key):
        response = unittest.mock.MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps(
            {"choices": [{"message": {"content": '{"ok": true}'}}]}
        ).encode()

        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(server.urllib.request, "urlopen", return_value=response) as urlopen,
        ):
            result = server.chat_completion_json([])

        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.openai.com/v1/chat/completions")
        self.assertEqual(json.loads(request.data)["model"], "gpt-4o-mini")
        self.assertEqual(result, {"ok": True})

    def test_rejects_invalid_mode_and_project_directory_types(self):
        with self.assertRaises(server.ApiError) as mode_error:
            server.run_extractor("theorem t : True := trivial", [], None)
        self.assertEqual(mode_error.exception.code, "invalid_mode")

        with self.assertRaises(server.ApiError) as project_error:
            server.validate_project_dir({"unexpected": "value"})
        self.assertEqual(project_error.exception.code, "invalid_project_dir")

    @patch.object(server, "compile_lean_source")
    @patch.object(server, "chat_completion_json")
    def test_formalization_returns_clarification_without_compiling(self, chat, compile_source):
        chat.return_value = {
            "status": "needs_clarification",
            "gaps": [{"category": "type", "question": "Which type is intended?"}],
            "assumptions": [],
            "lean_source": "",
        }

        result = server.formalize_statement("For all x, x + 0 = x", {}, None)

        self.assertEqual(result["status"], "needs_clarification")
        self.assertEqual(len(result["gaps"]), 1)
        compile_source.assert_not_called()

    @patch.object(server, "chat_completion_json")
    def test_rejects_clarification_response_without_any_gap(self, chat):
        chat.return_value = {
            "status": "needs_clarification",
            "gaps": [],
            "assumptions": [],
            "lean_source": "",
        }

        with self.assertRaises(server.ApiError) as error:
            server.formalize_statement("True", {}, None)

        self.assertEqual(error.exception.code, "invalid_model_response")

    @patch.object(server, "compile_lean_source")
    @patch.object(server, "chat_completion_json")
    def test_formalization_marks_verified_only_after_successful_lean_check(
        self, chat, compile_source
    ):
        chat.return_value = {
            "status": "ready",
            "gaps": [],
            "assumptions": [],
            "lean_source": "theorem t : True := trivial",
        }
        compile_source.return_value = {"passed": True, "diagnostics": [], "output": ""}

        result = server.formalize_statement("True", {}, None)

        self.assertTrue(result["verified"])
        self.assertEqual(result["status"], "verified")
        compile_source.assert_called_once_with("theorem t : True := trivial", None)

    @patch.object(server, "compile_lean_source")
    @patch.object(server, "chat_completion_json")
    def test_formalization_never_compiles_model_generated_placeholder(
        self, chat, compile_source
    ):
        chat.return_value = {
            "status": "ready",
            "gaps": [],
            "assumptions": [],
            "lean_source": "theorem t : True := by sorry",
        }

        result = server.formalize_statement("True", {}, None)

        self.assertEqual(result["status"], "validation_failed")
        self.assertFalse(result["verified"])
        compile_source.assert_not_called()

    @patch.object(server.subprocess, "run")
    @patch.object(server, "load_api_key", return_value="unit-test-secret")
    @patch.object(server, "EXTRACTOR_CLI", Path(__file__))
    def test_extractor_error_redacts_api_key(self, _load_key, run):
        run.return_value = subprocess.CompletedProcess(
            args=[], returncode=1, stdout="", stderr="request failed: unit-test-secret"
        )

        with self.assertRaises(server.ApiError) as error:
            server.run_extractor("theorem t : True := trivial", "standard", None)

        self.assertNotIn("unit-test-secret", error.exception.message)
        self.assertIn("[redacted API key]", error.exception.message)


if __name__ == "__main__":
    unittest.main()
