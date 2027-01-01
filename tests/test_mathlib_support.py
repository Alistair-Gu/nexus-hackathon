"""Unit tests for Mathlib module detection, project resolution, and header error handling."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "lean_extractor" / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from lean_runner import (  # noqa: E402
    annotate_missing_mathlib_diagnostics,
    detect_mathlib_project_dir,
    extract_imported_modules,
    file_has_imports,
    lake_project_has_mathlib,
    resolve_project_dir,
    uses_mathlib,
)
from server import AppContext, create_server  # noqa: E402


class TestMathlibImportDetection(unittest.TestCase):
    def test_extract_imported_modules_handles_module_syntax_and_comments(self) -> None:
        source = """/-
import Fake.Commented
/- nested comment import Fake.Nested -/
-/
-- import Fake.LineComment
module

public import Mathlib.Algebra.Star.Basic
meta import Mathlib.Tactic.Ring
public meta import Mathlib.Data.Real.Basic
import all Mathlib.Algebra.Ring.CharZero
import Init.Data.Nat.Basic

@[expose] public section
theorem foo : True := by
  have _ := "import Fake.InBody"
  trivial
"""
        mods = extract_imported_modules(source)
        self.assertEqual(
            mods,
            [
                "Mathlib.Algebra.Star.Basic",
                "Mathlib.Tactic.Ring",
                "Mathlib.Data.Real.Basic",
                "Mathlib.Algebra.Ring.CharZero",
                "Init.Data.Nat.Basic",
            ],
        )
        self.assertTrue(file_has_imports(source))
        self.assertTrue(uses_mathlib(source))

    def test_self_contained_file_has_no_imports_or_mathlib(self) -> None:
        source = """-- No imports here
theorem add_zero (n : Nat) : n + 0 = n := by
  rfl
"""
        self.assertEqual(extract_imported_modules(source), [])
        self.assertFalse(file_has_imports(source))
        self.assertFalse(uses_mathlib(source))

    def test_mathlib_basic_example_detected(self) -> None:
        example = ROOT / "lean_extractor" / "examples" / "mathlib_Basic.lean"
        self.assertTrue(example.exists())
        text = example.read_text(encoding="utf-8")
        self.assertTrue(file_has_imports(text))
        self.assertTrue(uses_mathlib(text))
        mods = extract_imported_modules(text)
        self.assertIn("Mathlib.Algebra.Star.Basic", mods)
        self.assertIn("Mathlib.Algebra.Ring.CharZero", mods)


class TestMathlibProjectResolution(unittest.TestCase):
    def _make_lake_project(self, root: Path, with_mathlib: bool = False) -> Path:
        root.mkdir(parents=True, exist_ok=True)
        (root / "lakefile.lean").write_text("import Lake\nopen Lake DSL\npackage test\n", encoding="utf-8")
        if with_mathlib:
            (root / ".lake" / "packages" / "mathlib").mkdir(parents=True, exist_ok=True)
        return root

    def test_lake_project_has_mathlib_via_packages_or_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            plain = self._make_lake_project(Path(tmp) / "plain", with_mathlib=False)
            self.assertFalse(lake_project_has_mathlib(plain))

            with_pkg = self._make_lake_project(Path(tmp) / "with_pkg", with_mathlib=True)
            self.assertTrue(lake_project_has_mathlib(with_pkg))

            with_manifest = self._make_lake_project(Path(tmp) / "with_manifest", with_mathlib=False)
            (with_manifest / "lake-manifest.json").write_text(
                json.dumps({"packages": [{"name": "mathlib"}]}),
                encoding="utf-8",
            )
            self.assertTrue(lake_project_has_mathlib(with_manifest))

    def test_resolve_project_dir_prefers_mathlib_env_when_nearest_lacks_mathlib(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            plain = self._make_lake_project(Path(tmp) / "plain", with_mathlib=False)
            lean_file = plain / "examples" / "Math.lean"
            lean_file.parent.mkdir(parents=True)
            math_src = "module\n\npublic import Mathlib.Tactic.Ring\n\ntheorem t : True := trivial\n"
            lean_file.write_text(math_src, encoding="utf-8")

            mathlib_proj = self._make_lake_project(Path(tmp) / "mathlib_proj", with_mathlib=True)
            with patch.dict(os.environ, {"MATHLIB_PROJECT_DIR": str(mathlib_proj)}, clear=False):
                self.assertEqual(detect_mathlib_project_dir(), mathlib_proj.resolve())
                self.assertEqual(
                    resolve_project_dir(lean_file=lean_file, source_text=math_src),
                    mathlib_proj.resolve(),
                )
                # Explicit project_dir always wins.
                self.assertEqual(
                    resolve_project_dir(
                        lean_file=lean_file,
                        source_text=math_src,
                        explicit_project_dir=plain,
                    ),
                    plain.resolve(),
                )
                # Temp file without Lake root also resolves via MATHLIB_PROJECT_DIR.
                self.assertEqual(
                    resolve_project_dir(lean_file=None, source_text=math_src),
                    mathlib_proj.resolve(),
                )

            # Non-Mathlib imports still use the nearest Lake root.
            local_src = "import MyLocal.Helper\n\ntheorem t : True := trivial\n"
            with patch.dict(os.environ, {"MATHLIB_PROJECT_DIR": str(mathlib_proj)}, clear=False):
                self.assertEqual(
                    resolve_project_dir(lean_file=lean_file, source_text=local_src),
                    plain.resolve(),
                )

    def test_annotate_missing_mathlib_diagnostics_adds_hint_once(self) -> None:
        source = "module\npublic import Mathlib.Algebra.Star.Basic\n"
        payload = {
            "file": "foo.lean",
            "theorems": [],
            "steps": [],
            "diagnostics": [
                {
                    "severity": "error",
                    "line": 1,
                    "col": 0,
                    "message": "foo.lean:1:0: error: unknown module prefix 'Mathlib'",
                }
            ],
        }
        annotated = annotate_missing_mathlib_diagnostics(payload, source, project_dir=Path("/tmp/no_mathlib"))
        msg = annotated["diagnostics"][0]["message"]
        self.assertIn("Hint: This file imports Mathlib modules", msg)
        self.assertIn("does not have Mathlib installed", msg)
        self.assertIn("MATHLIB_PROJECT_DIR", msg)
        self.assertIn("lean_extractor/mathlib_project/setup.sh", msg)


class TestServerMathlibEndpoints(unittest.TestCase):
    def _req(self, base: str, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        req = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_health_and_translate_respect_mathlib_project_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mathlib_proj = Path(tmp) / "mathlib_proj"
            mathlib_proj.mkdir()
            (mathlib_proj / "lakefile.lean").write_text("import Lake\n", encoding="utf-8")
            (mathlib_proj / ".lake" / "packages" / "mathlib").mkdir(parents=True)

            ctx = AppContext(
                out_root=Path(tmp) / "out",
                style_path=Path(tmp) / "out" / "style" / "profile.json",
                default_llm_backend="none",
                default_project_dir=mathlib_proj,
            )
            srv = create_server("127.0.0.1", 0, ctx)
            base = f"http://127.0.0.1:{srv.server_address[1]}"
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                st, health = self._req(base, "GET", "/api/health")
                self.assertEqual(st, 200)
                self.assertTrue(health["mathlib_available"])
                self.assertEqual(health["mathlib_project_dir"], str(mathlib_proj.resolve()))

                fake_extract = Path(tmp) / "fake_extract"
                fake_extract.write_text("", encoding="utf-8")
                captured: dict[str, object] = {}

                def fake_run_extractor(extract_bin, lean_file, project_dir=None, timeout=120):
                    captured["project_dir"] = project_dir
                    captured["timeout"] = timeout
                    return {
                        "file": str(lean_file),
                        "theorems": [
                            {
                                "name": "mathlib_ok",
                                "type": "True",
                                "hypotheses": [],
                                "conclusion": "True",
                                "axioms_used": [],
                                "has_sorry": False,
                                "span": {"start_line": 3, "start_col": 0, "end_line": 3, "end_col": 32},
                            }
                        ],
                        "steps": [],
                        "diagnostics": [],
                    }

                with (
                    patch("lean_runner.default_extract_bin", return_value=fake_extract),
                    patch("lean_runner.run_extractor", side_effect=fake_run_extractor),
                ):
                    st, res = self._req(
                        base,
                        "POST",
                        "/api/translate",
                        {
                            "source": "module\npublic import Mathlib.Tactic.Ring\ntheorem mathlib_ok : True := by trivial\n",
                            "mode": "standard",
                            "backend": "none",
                        },
                    )
                self.assertEqual(st, 200)
                self.assertEqual(captured["project_dir"], mathlib_proj.resolve())
                self.assertEqual(captured["timeout"], 180)
                self.assertEqual(res["ir"]["theorems"][0]["name"], "mathlib_ok")
            finally:
                srv.shutdown()
                t.join(timeout=2)
                srv.server_close()


if __name__ == "__main__":
    unittest.main()
