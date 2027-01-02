"""Unit & integration tests for Phase 4 bidirectional incremental sync & HTTP server."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "lean_extractor" / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from server import AppContext, create_server  # noqa: E402
from env_resolver import EnvResolver  # noqa: E402
from lean_runner import LeanDiagnostic, VerificationResult  # noqa: E402
from style_memory import default_profile, load_profile, suggest_style_updates  # noqa: E402
from sync_diff import diff_lean_blocks, split_lean_theorems  # noqa: E402
from sync_engine import (  # noqa: E402
    apply_human_edit,
    apply_lean_edit,
    init_workspace,
    resolve_conflict,
    resolve_sync_gap,
    rollback_workspace,
    roundtrip_check,
)
from sync_ir import SyncWorkspace  # noqa: E402


MULTI_THM_LEAN = """-- Top file comment preserved verbatim
theorem thm_a (n : Nat) : n = n := by
  rfl

-- Comment between theorems
theorem thm_b (n : Nat) : n + 0 = n := by
  simp

theorem thm_c (P : Prop) (hp : P) : P := by
  exact hp
"""


class AcceptingLeanBackend:
    def __init__(self) -> None:
        self.verified_code: list[str] = []

    def verify_code(self, code: str, **kwargs: object) -> VerificationResult:
        self.verified_code.append(code)
        return VerificationResult(
            success=True,
            has_errors=False,
            has_sorry="sorry" in code,
            backend_name="test",
        )


class RejectingHeaderLeanBackend:
    def __init__(self) -> None:
        self.verified_code: list[str] = []

    def verify_code(self, code: str, **kwargs: object) -> VerificationResult:
        self.verified_code.append(code)
        if "theorem approved_header" in code:
            return VerificationResult(
                success=True,
                has_errors=False,
                has_sorry="sorry" in code,
                backend_name="test",
            )
        return VerificationResult(
            success=False,
            has_errors=True,
            has_sorry=False,
            diagnostics=[LeanDiagnostic("error", 1, 12, "unexpected token")],
            backend_name="test",
        )


class TestPhase4DiffAndSyncEngine(unittest.TestCase):
    def test_roundtrip_audit_detects_dropped_or_changed_hypothesis(self) -> None:
        lean_text = (
            "theorem positive_add (n : Nat) (h : n > 0) : n + 0 = n := by\n"
            "  simp\n"
        )
        ws = SyncWorkspace(
            workspace_id="hypothesis_audit",
            lean_text=lean_text,
            human_text="## positive_add\nStatement: `theorem positive_add (n : Nat) : n + 0 = n`",
        )
        report = roundtrip_check(ws)
        self.assertIn(
            "hypothesis_not_disclosed",
            {issue["code"] for issue in report["issues"]},
        )

        ws.human_text = (
            "## positive_add\n"
            "Statement: `theorem positive_add (n : Nat) (h : n ≥ 0) : n + 0 = n`"
        )
        report = roundtrip_check(ws)
        self.assertIn(
            "hypothesis_not_disclosed",
            {issue["code"] for issue in report["issues"]},
        )

        ws.human_text = (
            "## positive_add\n"
            "Statement: `theorem positive_add (n : Nat) (h : n > 0) : n + 1 = n`"
        )
        report = roundtrip_check(ws)
        self.assertIn(
            "conclusion_not_disclosed",
            {issue["code"] for issue in report["issues"]},
        )

        ws.human_text = (
            "## positive_add\n"
            "Statement: `theorem positive_add (n : Nat) (h : n > 0) : n + 0 = n`"
        )
        self.assertTrue(roundtrip_check(ws)["passed"])

    def test_cosmetic_edit_zero_updates_and_preserves_comments(self) -> None:
        ws = init_workspace(lean_text=MULTI_THM_LEAN, llm_backend="none")
        edited = MULTI_THM_LEAN.replace("  rfl", "  -- just reflexivity\n  rfl\n")
        deltas = diff_lean_blocks(MULTI_THM_LEAN, edited)
        by_name = {d.name: d.change_kind for d in deltas}
        self.assertEqual(by_name["thm_a"], "cosmetic_edit")
        self.assertEqual(by_name["thm_b"], "unchanged")
        self.assertEqual(by_name["thm_c"], "unchanged")

        apply_lean_edit(ws, edited, llm_backend="none")
        self.assertEqual(ws.metrics.theorems_updated, 0)
        self.assertEqual(ws.metrics.theorems_skipped, 3)
        self.assertEqual(ws.metrics.llm_calls_last_sync, 0)
        self.assertEqual(ws.status, "synced")

    def test_single_theorem_edit_skips_others_and_detects_sorry_and_axiom_drift(self) -> None:
        lean_with_ax = "axiom my_ax : ∀ (n : Nat), n = n\n\n" + MULTI_THM_LEAN
        ws = init_workspace(lean_text=lean_with_ax, llm_backend="none")
        # Edit only thm_b to use sorry, leave thm_a and thm_c untouched.
        edited = lean_with_ax.replace("  simp", "  sorry")
        apply_lean_edit(ws, edited, llm_backend="none")
        self.assertEqual(ws.metrics.theorems_updated, 1)
        self.assertEqual(ws.metrics.theorems_skipped, 2)
        self.assertIn("sorry_introduced", {a.code for a in ws.alerts})
        self.assertTrue(roundtrip_check(ws)["passed"])

        # Now switch thm_a to depend on custom axiom `my_ax`.
        edited2 = edited.replace("  rfl", "  exact my_ax n")
        apply_lean_edit(ws, edited2, llm_backend="none")
        self.assertIn("custom_axiom_introduced", {a.code for a in ws.alerts})
        self.assertIn("my_ax", ws.human_text)
        # Untouched comment remains byte-for-byte intact.
        self.assertIn("-- Comment between theorems", ws.lean_text)

    def test_three_way_conflict_pauses_and_resolves(self) -> None:
        ws = init_workspace(lean_text=MULTI_THM_LEAN, llm_backend="none")
        # Simulate concurrent semantic edit on Lean side (without syncing base_human_hash).
        lean_changed = MULTI_THM_LEAN.replace("  exact hp", "  assumption")
        new_lb = [b for b in split_lean_theorems(lean_changed) if b.name == "thm_c"][0]
        ws.lean_text = lean_changed
        # Now edit thm_c on the Human side as well.
        human_changed = ws.human_text.replace("`exact hp`", "`assumption` or user prose edit")
        apply_human_edit(ws, human_changed, llm_backend="none")

        self.assertEqual(ws.status, "conflict")
        open_conflicts = [c for c in ws.conflicts if c.status == "open"]
        self.assertEqual(len(open_conflicts), 1)
        self.assertEqual(open_conflicts[0].theorem_name, "thm_c")
        self.assertIn("conflict_detected", {a.code for a in ws.alerts})

        # Resolve explicitly via keep_lean.
        resolve_conflict(ws, open_conflicts[0].conflict_id, "keep_lean", llm_backend="none")
        self.assertEqual(ws.status, "synced")
        self.assertIn("assumption", ws.human_text)

    def test_targeted_gap_and_stale_resolution_invalidation(self) -> None:
        human_init = "## Theorem `div_thm`\nFor all a, b : ℝ, assume b ≠ 0, then a / b * b = a."
        lean_init = "theorem div_thm (a b : ℝ) (hb : b ≠ 0) : a / b * b = a := by\n  sorry\n"
        ws = init_workspace(lean_text=lean_init, human_text=human_init, llm_backend="none")

        # Edit to introduce an untyped variable + division without hypothesis.
        human_edit = "## Theorem `div_thm`\nFor all a, c, a / c * c = a."
        apply_human_edit(ws, human_edit, llm_backend="none")
        self.assertEqual(ws.status, "awaiting_clarification")
        gaps = ws.clarification_session["gaps"]
        cats = {g["category"] for g in gaps if g["status"] == "open"}
        self.assertIn("missing_type", cats)
        self.assertIn("implicit_hypothesis", cats)

        # Resolve both gaps -> workspace returns to synced & splices updated header!
        for g in list(gaps):
            if g["category"] == "missing_type" and g["status"] == "open":
                resolve_sync_gap(ws, g["id"], "real")
        for g in list(ws.clarification_session["gaps"]):
            if g["category"] == "implicit_hypothesis" and g["status"] == "open":
                resolve_sync_gap(ws, g["id"], "add_ne_zero")
        self.assertEqual(ws.status, "synced")
        self.assertIn("c ≠ 0", ws.lean_text)

        # Now swap denominator c -> d: must invalidate stale gap & re-ask for d!
        human_edit2 = "## Theorem `div_thm`\nFor all a, d : ℝ, a / d * d = a."
        apply_human_edit(ws, human_edit2, llm_backend="none")
        self.assertEqual(ws.status, "awaiting_clarification")
        open_now = [g for g in ws.clarification_session["gaps"] if g["status"] == "open"]
        self.assertTrue(any("d" in g["question"] for g in open_now))

    def test_opt_in_style_suggestions_and_rollback(self) -> None:
        profile = default_profile()
        before = "Let n be a natural number. We want to prove n = n."
        after = "Fix n be a natural number.\n1. Base case.\n2. Inductive step."
        sugs = suggest_style_updates(before, after, profile)
        keys = {s["rule_key"] for s in sugs}
        self.assertIn("phrasing.introduce_variable", keys)
        self.assertIn("layout", keys)
        # Profile itself is untouched.
        self.assertEqual(profile.phrasing["introduce_variable"], "Let")
        self.assertEqual(profile.layout, "flowing_paragraphs")

        # Rollback restores v1.
        ws = init_workspace(lean_text=MULTI_THM_LEAN, llm_backend="none")
        v1_lean = ws.lean_text
        apply_lean_edit(ws, MULTI_THM_LEAN.replace("  simp", "  rfl"), llm_backend="none")
        self.assertNotEqual(ws.lean_text, v1_lean)
        rollback_workspace(ws, 1)
        self.assertEqual(ws.lean_text, v1_lean)

    def test_sync_cli_flow(self) -> None:
        cli = ROOT / "lean_extractor" / "src" / "sync_cli.py"
        with tempfile.TemporaryDirectory() as tmp:
            lean_file = Path(tmp) / "Sample.lean"
            lean_file.write_text(MULTI_THM_LEAN, encoding="utf-8")
            out_root = Path(tmp) / "out"
            p1 = subprocess.run(
                [sys.executable, str(cli), "--out-root", str(out_root), "init", "--lean-file", str(lean_file), "--workspace-id", "ws_cli"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p1.returncode, 0, p1.stdout + p1.stderr)
            p2 = subprocess.run(
                [sys.executable, str(cli), "--out-root", str(out_root), "roundtrip-check", "ws_cli"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p2.returncode, 0, p2.stdout + p2.stderr)
            self.assertTrue(json.loads(p2.stdout)["passed"])


class TestPhase4HttpServer(unittest.TestCase):
    def test_app_context_confines_style_profile_to_output_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output_root = Path(tmp) / "out"
            ctx = AppContext(out_root=output_root, lean_backend=AcceptingLeanBackend())
            self.assertEqual(
                ctx.style_path,
                output_root.resolve() / "style" / "profile.json",
            )
            with self.assertRaisesRegex(ValueError, "must stay inside"):
                AppContext(
                    out_root=output_root,
                    style_path=Path(tmp) / "outside.json",
                    lean_backend=AcceptingLeanBackend(),
                )

    def _req(self, base: str, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        req = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            try:
                return exc.code, json.loads(exc.read().decode("utf-8"))
            finally:
                exc.close()

    def test_http_api_routes_and_optimistic_concurrency(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ctx = AppContext(
                out_root=Path(tmp) / "out",
                style_path=Path(tmp) / "out" / "style" / "profile.json",
                default_llm_backend="none",
                lean_backend=AcceptingLeanBackend(),
            )
            ctx.env_resolver = EnvResolver()
            ctx.env_resolver.upsert_entries(
                [
                    {
                        "name": "Nat.add_comm",
                        "kind": "theorem",
                        "module": "Init.Data.Nat.Basic",
                        "signature": "∀ (n m : Nat), n + m = m + n",
                    },
                    {
                        "name": "Nat.add_comm_helper",
                        "kind": "def",
                        "module": "Test",
                        "signature": "Nat → Nat",
                    },
                ]
            )
            srv = create_server("127.0.0.1", 0, ctx)
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            base = f"http://127.0.0.1:{port}"
            try:
                st, h = self._req(base, "GET", "/api/health")
                self.assertEqual(st, 200)
                self.assertEqual(h["status"], "ok")

                st, search = self._req(base, "GET", "/api/env/search?q=add_comm&kind=theorem")
                self.assertEqual(st, 200)
                self.assertEqual([item["name"] for item in search["results"]], ["Nat.add_comm"])

                st, clarification = self._req(
                    base,
                    "POST",
                    "/api/formalize",
                    {"statement": "For all x, y, x + y = y + x.", "backend": "none"},
                )
                self.assertEqual(st, 200)
                self.assertEqual(clarification["status"], "needs_clarification")
                self.assertTrue(clarification["gaps"][0]["trigger_text"])

                # The browser compatibility route must return a synthesized proof,
                # not the Phase 2 skeleton with a `sorry` body.
                st, generated = self._req(
                    base,
                    "POST",
                    "/api/formalize",
                    {"statement": "For all n : ℕ, n = n.", "backend": "none"},
                )
                self.assertEqual(st, 200)
                self.assertEqual(generated["status"], "verified")
                self.assertTrue(generated["verified"])
                self.assertIn("rfl", generated["lean_source"])
                self.assertNotIn("sorry", generated["lean_source"])
                proof_file = Path(tmp) / "out" / "formalize" / f"{generated['session_id']}.proof.lean"
                self.assertEqual(proof_file.read_text(encoding="utf-8"), generated["lean_source"])

                # Style GET/PUT.
                st, prof = self._req(base, "PUT", "/api/style", {"layout": "numbered_steps"})
                self.assertEqual(st, 200)
                self.assertEqual(prof["layout"], "numbered_steps")

                # Formalize start -> answer -> skip verify.
                st, sess = self._req(base, "POST", "/api/formalize/start", {"text": "For all x, y, x + y = y + x.", "backend": "none"})
                self.assertEqual(st, 200)
                self.assertEqual(sess["state"], "AWAITING_USER_CLARIFICATION")
                gid = sess["gaps"][0]["id"]
                st, sess2 = self._req(
                    base,
                    "POST",
                    f"/api/formalize/{sess['session_id']}/answer",
                    {"answers": {gid: "nat"}, "skip_verify": True},
                )
                self.assertEqual(st, 200)
                self.assertEqual(sess2["state"], "HEADER_VERIFIED")
                self.assertIn("(x y : Nat)", sess2["skeleton_code"])

                # Sync init -> edit -> stale version returns 409!
                st, ws = self._req(base, "POST", "/api/sync/init", {"lean_text": MULTI_THM_LEAN, "backend": "none"})
                self.assertEqual(st, 200)
                wid = ws["workspace_id"]
                self.assertEqual(ws["sync_version"], 1)

                st, ws2 = self._req(
                    base,
                    "POST",
                    f"/api/sync/{wid}/edit",
                    {"side": "lean", "text": MULTI_THM_LEAN.replace("  simp", "  rfl"), "expected_sync_version": 1, "skip_verify": True},
                )
                self.assertEqual(st, 200)
                self.assertEqual(ws2["sync_version"], 2)
                self.assertEqual(ws2["metrics"]["theorems_updated"], 1)

                st, err = self._req(
                    base,
                    "POST",
                    f"/api/sync/{wid}/edit",
                    {"side": "lean", "text": MULTI_THM_LEAN, "expected_sync_version": 1, "skip_verify": True},
                )
                self.assertEqual(st, 409)
                self.assertEqual(err["current_sync_version"], 2)

                # Rollback to v1.
                st, ws3 = self._req(base, "POST", f"/api/sync/{wid}/rollback", {"target_sync_version": 1})
                self.assertEqual(st, 200)
                self.assertEqual(ws3["lean_text"], MULTI_THM_LEAN)
            finally:
                srv.shutdown()
                srv.server_close()
                ctx.env_resolver.close()

    def test_header_verification_error_is_actionable_and_not_answerable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            backend = RejectingHeaderLeanBackend()
            ctx = AppContext(
                out_root=Path(tmp) / "out",
                style_path=Path(tmp) / "out" / "style" / "profile.json",
                default_llm_backend="none",
                lean_backend=backend,
            )
            srv = create_server("127.0.0.1", 0, ctx)
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            base = f"http://127.0.0.1:{srv.server_address[1]}"
            try:
                status, failed = self._req(
                    base,
                    "POST",
                    "/api/formalize",
                    {"statement": "For all n : ℕ, n = n.", "backend": "none"},
                )
                self.assertEqual(status, 200)
                self.assertEqual(failed["status"], "needs_clarification")
                self.assertIn("theorem", failed["lean_source"])
                self.assertEqual(failed["validation"]["diagnostics"][0]["message"], "unexpected token")
                header_gap = next(gap for gap in failed["gaps"] if gap["category"] == "header_change_request")

                status, retry = self._req(
                    base,
                    "POST",
                    "/api/formalize",
                    {
                        "session_id": failed["session_id"],
                        "clarifications": {header_gap["id"]: "Please fix the header"},
                    },
                )
                self.assertEqual(status, 400)
                self.assertIn("replace_header", retry["error"])
                self.assertEqual(len(backend.verified_code), 1)

                status, reapplied = self._req(
                    base,
                    "POST",
                    "/api/formalize",
                    {
                        "session_id": failed["session_id"],
                        "clarifications": {
                            header_gap["id"]: {
                                "kind": "replace_header",
                                "header_code": header_gap["proposed_header"],
                            }
                        },
                    },
                )
                self.assertEqual(status, 200)
                self.assertEqual(len(backend.verified_code), 2)
                self.assertEqual(reapplied["status"], "needs_clarification")
                header_gap = next(
                    gap for gap in reapplied["gaps"]
                    if gap["category"] == "header_change_request"
                )

                replacement = "theorem approved_header (n : Nat) : n = n"
                status, accepted = self._req(
                    base,
                    "POST",
                    "/api/formalize",
                    {
                        "session_id": failed["session_id"],
                        "clarifications": {
                            header_gap["id"]: {
                                "kind": "replace_header",
                                "header_code": replacement,
                            }
                        },
                    },
                )
                self.assertEqual(status, 200)
                self.assertEqual(accepted["status"], "verified")
                self.assertIn(replacement, accepted["lean_source"])
                self.assertEqual(len(backend.verified_code), 3)

                status, staged = self._req(
                    base,
                    "POST",
                    "/api/formalize/start",
                    {"text": "For all n : ℕ, n = n.", "backend": "none"},
                )
                self.assertEqual(status, 200)
                self.assertEqual(staged["state"], "AWAITING_USER_CLARIFICATION")
                staged_gap = next(
                    gap for gap in staged["gaps"]
                    if gap["category"] == "header_change_request"
                )
                self.assertFalse(staged_gap["allow_free_text"])

                status, staged_retry = self._req(
                    base,
                    "POST",
                    f"/api/formalize/{staged['session_id']}/answer",
                    {
                        "answers": {
                            staged_gap["id"]: {
                                "kind": "replace_header",
                                "header_code": replacement,
                            }
                        }
                    },
                )
                self.assertEqual(status, 200)
                self.assertEqual(staged_retry["state"], "HEADER_VERIFIED")
                self.assertEqual(
                    staged_retry["header_locks"]["draft_thm_1"]["header_code"],
                    replacement,
                )
                self.assertEqual(len(backend.verified_code), 5)
            finally:
                srv.shutdown()
                t.join(timeout=2)
                srv.server_close()

    def test_unapproved_placeholder_failure_is_not_a_header_repair_request(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ctx = AppContext(
                out_root=Path(tmp) / "out",
                style_path=Path(tmp) / "out" / "style" / "profile.json",
                default_llm_backend="none",
                lean_backend=AcceptingLeanBackend(),
            )
            srv = create_server("127.0.0.1", 0, ctx)
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            base = f"http://127.0.0.1:{srv.server_address[1]}"

            def blocked_synthesis(session, **_kwargs):
                session.proof_code = "theorem test : True := by\n  sorry\n"
                return {
                    "completed": False,
                    "reason": "guardrail_violation",
                    "errors": [
                        "Unapproved `sorry`/`admit` detected: found 1 placeholder(s), but user only approved 0 step(s)."
                    ],
                }

            try:
                with patch("server.run_synthesis_and_repair", side_effect=blocked_synthesis):
                    status, result = self._req(
                        base,
                        "POST",
                        "/api/formalize",
                        {"statement": "For all n : Nat, n = n.", "backend": "none"},
                    )

                self.assertEqual(status, 200)
                self.assertEqual(result["status"], "proof_generation_blocked")
                self.assertFalse(result["verified"])
                self.assertEqual(result["gaps"], [])
                self.assertIn("Unapproved `sorry`/`admit`", result["validation"]["diagnostics"][0]["message"])
            finally:
                srv.shutdown()
                t.join(timeout=2)
                srv.server_close()
                if ctx.env_resolver:
                    ctx.env_resolver.close()


if __name__ == "__main__":
    unittest.main()
