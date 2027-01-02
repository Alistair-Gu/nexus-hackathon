"""Unit & integration test suite covering Phase 1 regression, Phase 2, and Phase 3."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "lean_extractor" / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from clarification_engine import apply_answer, escalate_semantic_error, refresh_gaps  # noqa: E402
from draft_ir import ClarificationSession, HeaderLock, make_header_hash, session_from_dict  # noqa: E402
from env_resolver import EnvResolver  # noqa: E402
from error_triage import triage_diagnostics  # noqa: E402
from gap_detector import can_synthesize, detect_gaps  # noqa: E402
from human_parser import parse_human_proof_offline  # noqa: E402
from ir_builder import build_proof_ir, proof_ir_to_dict  # noqa: E402
from lean_repl import LeanLspBackend  # noqa: E402
from lean_runner import ColdLeanBackend, LeanBackend, LeanDiagnostic, VerificationResult, parse_lean_json_diagnostics  # noqa: E402
from lowerer import lower_proof_ir  # noqa: E402
from refiner import _build_prompt, refine_proof  # noqa: E402
from repair_loop import (  # noqa: E402
    check_header_lock_invariant,
    check_no_unapproved_placeholders,
    run_synthesis_and_repair,
)
from skeleton_synthesizer import SynthesisBlockedError, synthesize_skeleton, verify_skeleton  # noqa: E402
from style_memory import default_profile, resolve_profile_path  # noqa: E402


class FakeLeanBackend(LeanBackend):
    """Scripted mock LeanBackend returning queued VerificationResults."""

    def __init__(self, results: list[VerificationResult]) -> None:
        self._results = list(results)
        self.calls: list[str] = []

    def verify_code(self, code: str, filename: str = "Check.lean", project_dir: Path | None = None) -> VerificationResult:
        self.calls.append(code)
        if not self._results:
            return VerificationResult(success=True, has_errors=False, has_sorry=False, backend_name="fake")
        return self._results.pop(0)


class TestPhase1Regression(unittest.TestCase):
    def test_style_profile_paths_cannot_escape_output_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "output"
            valid = root / "style" / "profile.json"
            self.assertEqual(resolve_profile_path(valid, root=root), valid.resolve())
            with self.assertRaisesRegex(ValueError, "must stay inside"):
                resolve_profile_path(Path(tmp) / "outside.json", root=root)

    def test_structured_binders_and_offline_refiner(self) -> None:
        raw_extract = {
            "file": "Demo.lean",
            "theorems": [
                {
                    "name": "add_zero_demo",
                    "type": "∀ (n : Nat), n + 0 = n",
                    "hypotheses": [{"name": "n", "type": "Nat", "binder_info": "explicit"}],
                    "conclusion": "n + 0 = n",
                    "axioms_used": ["propext"],
                    "has_sorry": False,
                    "span": {"start_line": 1, "start_col": 0, "end_line": 4, "end_col": 26},
                }
            ],
            "steps": [
                {
                    "kind": "tactic",
                    "tactic": "induction n with | zero => rfl | succ k ih => simp [ih]",
                    "span": {"start_line": 2, "start_col": 2, "end_line": 4, "end_col": 26},
                    "goals_before": ["n : Nat\n⊢ n + 0 = n"],
                    "goals_after": [],
                }
            ],
            "diagnostics": [],
        }
        ir = proof_ir_to_dict(build_proof_ir(raw_extract))
        self.assertEqual(ir["theorems"][0]["hypotheses"][0]["name"], "n")
        self.assertEqual(ir["theorems"][0]["conclusion"], "n + 0 = n")

        lowered = lower_proof_ir(ir)
        from dataclasses import asdict
        structured, md, report, used_fallback = refine_proof(
            asdict(lowered),
            default_profile(),
            mode="standard",
            backend="none",
        )
        self.assertTrue(used_fallback)
        self.assertTrue(report.passed)
        self.assertIn("add_zero_demo", md)
        self.assertEqual(len(structured["theorems"]), 1)

    def test_term_mode_proofs_receive_human_explanations(self) -> None:
        raw_extract = {
            "file": "Pascal.lean",
            "theorems": [
                {
                    "name": "pascal",
                    "type": "∀ (n k : Nat), Nat.choose (n + 1) (k + 1) = Nat.choose n k + Nat.choose n (k + 1)",
                    "dependencies": ["Nat.choose_succ_succ"],
                    "axioms_used": [],
                    "has_sorry": False,
                    "span": {"start_line": 1, "start_col": 0, "end_line": 3, "end_col": 50},
                }
            ],
            "steps": [],
            "diagnostics": [],
        }
        lowered = lower_proof_ir(proof_ir_to_dict(build_proof_ir(raw_extract)))
        from dataclasses import asdict

        lowered_data = asdict(lowered)
        self.assertEqual(
            lowered_data["theorems"][0]["dependencies"],
            ["Nat.choose_succ_succ"],
        )

        system_prompt, user_prompt = _build_prompt(lowered_data, default_profile(), "standard")
        self.assertIn("term mode", system_prompt)
        self.assertIn("Nat.choose_succ_succ", user_prompt)

        structured, _, report, used_fallback = refine_proof(
            lowered_data,
            default_profile(),
            mode="standard",
            backend="none",
        )
        self.assertTrue(used_fallback)
        self.assertTrue(report.passed)
        self.assertTrue(structured["theorems"][0]["blocks"][0]["text"])
        self.assertIn("term-mode proof", structured["theorems"][0]["blocks"][0]["text"])

        from validator import validate_output

        header_only = {"theorems": [{"id": "thm_1", "header": "pascal", "blocks": []}]}
        header_report = validate_output(lowered_data, header_only, mode="standard")
        self.assertIn(
            "missing_term_mode_explanation",
            {violation.code for violation in header_report.violations},
        )

    def test_parse_lean_json_diagnostics(self) -> None:
        stdout = (
            '{"severity":"warning","pos":{"line":3,"column":2},"data":"declaration uses \'sorry\'"}\n'
            '{"severity":"error","pos":{"line":5,"column":4},"endPos":{"line":5,"column":9},"data":"type mismatch"}\n'
        )
        diags = parse_lean_json_diagnostics(stdout)
        self.assertEqual(len(diags), 2)
        self.assertEqual(diags[0].severity, "warning")
        self.assertEqual(diags[1].severity, "error")
        self.assertEqual(diags[1].end_col, 9)

    def test_successful_lean_run_ignores_toolchain_stderr_warning(self) -> None:
        proc = subprocess.CompletedProcess(
            args=["lean", "--json"],
            returncode=0,
            stdout="",
            stderr="warning: failed to query latest release, using existing toolchain\n",
        )
        with patch("lean_runner.subprocess.run", return_value=proc):
            result = ColdLeanBackend().verify_code("theorem sample : True := by trivial")
        self.assertTrue(result.success)
        self.assertEqual(result.diagnostics, [])

    def test_latex_theorem_environment_parses_clean_statement(self) -> None:
        draft = parse_human_proof_offline(
            r"""\begin{theorem}
For all $n : \mathbb{N}$, $n + 0 = n$.
\end{theorem}
\begin{proof}
Apply $\operatorname{Nat.add_zero}$.
\end{proof}""",
            session_id="latex_sample",
        )
        theorem = draft.theorems[0]
        self.assertEqual(theorem.parameters[0].type_expr, "Nat")
        self.assertEqual(theorem.goal_expr_lean, "n + 0 = n")

    def test_suppose_prove_requires_clarification_for_english_predicates(self) -> None:
        untyped = parse_human_proof_offline(
            "Suppose n is even; prove n + n is even."
        ).theorems[0]
        self.assertIsNone(untyped.hypotheses[0].lean_expr)
        self.assertIsNone(untyped.goal_expr_lean)
        self.assertIsNone(untyped.parameters[0].type_expr)
        untyped_gaps = detect_gaps(
            parse_human_proof_offline(
                "Suppose n is even; prove n + n is even."
            )
        )
        self.assertTrue(
            {"missing_type", "implicit_hypothesis", "goal_translation"}
            <= {gap.category for gap in untyped_gaps}
        )

        draft = parse_human_proof_offline(
            r"""\begin{theorem}
Suppose n : Nat is even; prove n + n is even.
\end{theorem}
\begin{proof}
By the definition of evenness.
\end{proof}"""
        )
        theorem = draft.theorems[0]
        self.assertIsNone(theorem.hypotheses[0].lean_expr)
        self.assertIsNone(theorem.goal_expr_lean)
        self.assertEqual(theorem.parameters[0].type_expr, "Nat")
        self.assertEqual(theorem.steps[0].human_text, "By the definition of evenness.")
        session = ClarificationSession(session_id="latex_even", draft_ir=draft)
        refresh_gaps(session, include_body_gaps=False)
        hypothesis_gap = next(
            gap for gap in session.blocking_open_gaps()
            if gap.category == "implicit_hypothesis"
        )
        goal_gap = next(
            gap for gap in session.blocking_open_gaps()
            if gap.category == "goal_translation"
        )
        apply_answer(session, hypothesis_gap.id, "n % 2 = 0", include_body_gaps=False)
        apply_answer(
            session,
            goal_gap.id,
            "(n + n) % 2 = 0",
            include_body_gaps=False,
        )
        self.assertEqual(session.blocking_open_gaps(), [])
        skeleton, _, _ = synthesize_skeleton(session)
        self.assertIn("(h1 : n % 2 = 0)", skeleton)
        self.assertIn(": (n + n) % 2 = 0", skeleton)

    def test_untranslatable_explicit_hypothesis_requires_user_lean_expression(self) -> None:
        draft = parse_human_proof_offline("Suppose n is positive; prove n = n.")
        session = ClarificationSession(session_id="untranslated_hypothesis", draft_ir=draft)
        refresh_gaps(session)
        gap = next(g for g in session.blocking_open_gaps() if ".hypothesis:" in g.target_ref)
        apply_answer(session, gap.id, "0 < n")
        self.assertEqual(session.draft_ir.theorems[0].hypotheses[0].lean_expr, "0 < n")
        self.assertFalse(
            any(".hypothesis:" in g.target_ref for g in session.blocking_open_gaps())
        )


class TestPhase2BenchmarksAndEngine(unittest.TestCase):
    def test_incomplete_benchmark_100_percent_ask_rate(self) -> None:
        bench_path = ROOT / "benchmarks" / "phase2_gap_suite" / "incomplete_cases.jsonl"
        for line in bench_path.read_text(encoding="utf-8").splitlines():
            case = json.loads(line)
            draft = parse_human_proof_offline(case["text"], session_id=case["id"])
            gaps = detect_gaps(draft, include_body_gaps=True)
            allowed, blocking = can_synthesize(gaps)
            self.assertFalse(allowed, f"Case {case['id']} should block synthesis: {case['text']}")
            got_cats = {g.category for g in blocking}
            for exp_cat in case["expected_categories"]:
                self.assertIn(
                    exp_cat,
                    got_cats,
                    f"Case {case['id']} missing expected gap `{exp_cat}`; got {got_cats}",
                )

    def test_complete_benchmark_zero_spurious_gaps(self) -> None:
        bench_path = ROOT / "benchmarks" / "phase2_gap_suite" / "complete_cases.jsonl"
        for line in bench_path.read_text(encoding="utf-8").splitlines():
            case = json.loads(line)
            draft = parse_human_proof_offline(case["text"], session_id=case["id"])
            gaps = detect_gaps(draft, include_body_gaps=True)
            allowed, blocking = can_synthesize(gaps)
            self.assertTrue(
                allowed,
                f"Complete case {case['id']} emitted spurious gap(s): {[(g.category, g.question) for g in blocking]}",
            )

    def test_secondary_gap_loop_nat_sub_and_skeleton(self) -> None:
        # "a - b = a" initially only has missing_type; choosing Nat MUST trigger implicit_hypothesis (nat_sub)!
        draft = parse_human_proof_offline("For all a, b, a - b = a.", session_id="sess_sub")
        session = ClarificationSession(session_id="sess_sub", draft_ir=draft)
        refresh_gaps(session, include_body_gaps=False)

        with self.assertRaises(SynthesisBlockedError):
            synthesize_skeleton(session)

        type_gap = session.blocking_open_gaps()[0]
        self.assertEqual(type_gap.category, "missing_type")
        apply_answer(session, type_gap.id, "nat", include_body_gaps=False)

        open_after = session.blocking_open_gaps()
        self.assertEqual(len(open_after), 1)
        self.assertEqual(open_after[0].category, "implicit_hypothesis")

        apply_answer(session, open_after[0].id, "add_le", include_body_gaps=False)
        self.assertEqual(session.blocking_open_gaps(), [])

        code, trace_map, locks = synthesize_skeleton(session)
        self.assertIn("(a b : Nat)", code)
        self.assertIn(":= by", code)
        self.assertIn("sorry", code)
        self.assertTrue(trace_map)
        self.assertIn("draft_thm_1", locks)

        ver = verify_skeleton(
            session,
            backend=FakeLeanBackend([
                VerificationResult(
                    success=True,
                    has_errors=False,
                    has_sorry=True,
                    diagnostics=[LeanDiagnostic("warning", 3, 2, "declaration uses 'sorry'")],
                    backend_name="fake",
                )
            ]),
        )
        self.assertTrue(ver.success)
        self.assertEqual(session.state, "HEADER_VERIFIED")

    def test_header_change_request_requires_explicit_replacement_header(self) -> None:
        draft = parse_human_proof_offline("For all n : ℕ, n = n.", session_id="sess_header_error")
        session = ClarificationSession(session_id="sess_header_error", draft_ir=draft)
        synthesize_skeleton(session)
        gap = escalate_semantic_error(
            session,
            "Lean rejected the generated theorem header.",
            target_ref=draft.theorems[0].id,
            category="header_change_request",
        )

        self.assertFalse(gap.allow_free_text)
        with self.assertRaisesRegex(ValueError, "replace_header"):
            apply_answer(session, gap.id, "Please fix the syntax")
        self.assertEqual(gap.status, "open")

        with self.assertRaisesRegex(ValueError, "without a proof body"):
            apply_answer(
                session,
                gap.id,
                {"kind": "replace_header", "header_code": "theorem approved_header : True := by rfl"},
            )
        self.assertNotIn(draft.theorems[0].id, session.header_overrides)

        replacement = "theorem approved_header (n : Nat) : n = n"
        apply_answer(
            session,
            gap.id,
            {"kind": "replace_header", "header_code": replacement},
        )
        restored = session_from_dict(session.to_dict())
        self.assertEqual(restored.header_overrides[draft.theorems[0].id], replacement)

        code, _, locks = synthesize_skeleton(restored)
        self.assertIn(replacement + " := by", code)
        self.assertEqual(locks[draft.theorems[0].id].name, "approved_header")
        self.assertEqual(locks[draft.theorems[0].id].binders[0]["name"], "n")
        self.assertEqual(locks[draft.theorems[0].id].conclusion, "n = n")

    def test_header_change_request_accepts_proposed_header_as_is(self) -> None:
        draft = parse_human_proof_offline("For all n : ℕ, n = n.", session_id="sess_header_same")
        session = ClarificationSession(session_id="sess_header_same", draft_ir=draft)
        synthesize_skeleton(session)
        gap = escalate_semantic_error(
            session,
            "Lean rejected the generated theorem header.",
            target_ref=draft.theorems[0].id,
            category="header_change_request",
        )
        proposed_header = session.header_locks[draft.theorems[0].id].header_code

        apply_answer(
            session,
            gap.id,
            {"kind": "replace_header", "header_code": proposed_header},
        )

        self.assertEqual(session.header_overrides[draft.theorems[0].id], proposed_header)
        code, _, locks = synthesize_skeleton(session)
        self.assertIn(proposed_header + " := by", code)
        self.assertEqual(locks[draft.theorems[0].id].header_code, proposed_header)

    def test_resolved_gap_is_not_reasked_after_reparsing_source(self) -> None:
        source = "For all a, b : ℝ, a / b * b = a."
        draft = parse_human_proof_offline(source, session_id="sess_resolved_gap")
        session = ClarificationSession(session_id="sess_resolved_gap", draft_ir=draft)
        refresh_gaps(session)

        gap = next(g for g in session.blocking_open_gaps() if g.category == "implicit_hypothesis")
        apply_answer(session, gap.id, "b ≠ 0")
        resolved = next(g for g in session.gaps if g.id == gap.id)
        self.assertEqual(resolved.status, "resolved")

        reparsed = parse_human_proof_offline(source, session_id="sess_resolved_gap")
        reparsed.theorems[0].id = draft.theorems[0].id
        gaps = detect_gaps(reparsed, existing_gaps=session.gaps)
        self.assertFalse(any(g.status == "open" and g.dedup_key == gap.dedup_key for g in gaps))

    def test_formalize_cli_pause_and_resume(self) -> None:
        cli = ROOT / "lean_extractor" / "src" / "formalize_cli.py"
        with tempfile.TemporaryDirectory() as tmp:
            out_root = Path(tmp) / "out"
            # Step 1: Run incomplete statement non-interactively -> exit 3 (awaiting clarification).
            p1 = subprocess.run(
                [
                    sys.executable,
                    str(cli),
                    "--text",
                    "For all x, y, x + y = y + x.",
                    "--backend",
                    "none",
                    "--no-interactive",
                    "--out-root",
                    str(out_root),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p1.returncode, 3, p1.stdout + p1.stderr)
            sess_files = list((out_root / "sessions").glob("*.json"))
            self.assertEqual(len(sess_files), 1)
            session_id = sess_files[0].stem
            sess_data = json.loads(sess_files[0].read_text(encoding="utf-8"))
            gap_id = sess_data["gaps"][0]["id"]

            # Step 2: Resume with answers JSON -> exit 0, skeleton generated.
            answers_file = Path(tmp) / "answers.json"
            answers_file.write_text(json.dumps({gap_id: "nat"}), encoding="utf-8")
            p2 = subprocess.run(
                [
                    sys.executable,
                    str(cli),
                    "--resume",
                    session_id,
                    "--answers",
                    str(answers_file),
                    "--backend",
                    "none",
                    "--no-interactive",
                    "--skip-verify",
                    "--out-root",
                    str(out_root),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p2.returncode, 0, p2.stdout + p2.stderr)
            skel = out_root / "formalize" / f"{session_id}.skeleton.lean"
            self.assertTrue(skel.exists())
            content = skel.read_text(encoding="utf-8")
            self.assertIn("(x y : Nat)", content)
            self.assertIn("sorry", content)


class TestPhase3ResolverTriageAndRepair(unittest.TestCase):
    def test_env_resolver_fts5_and_ambiguity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "env.sqlite"
            r = EnvResolver(db_path=db, ambiguity_margin=0.25)
            r.upsert_entries(
                [
                    {
                        "name": "Nat.add_comm",
                        "kind": "theorem",
                        "module": "Init.Data.Nat.Basic",
                        "signature": "∀ (n m : Nat), n + m = m + n",
                        "docstring": "Commutativity of natural number addition.",
                    },
                    {
                        "name": "Bornology.IsBounded",
                        "kind": "def",
                        "module": "Mathlib.Topology.Bornology.Basic",
                        "signature": "Set α → Prop",
                        "docstring": "A bounded set in a bornology.",
                    },
                    {
                        "name": "Metric.isBounded_iff",
                        "kind": "theorem",
                        "module": "Mathlib.Topology.MetricSpace.Bounded",
                        "signature": "IsBounded s ↔ ∃ C, ∀ x ∈ s, ∀ y ∈ s, dist x y ≤ C",
                        "docstring": "Characterization of a bounded set in a metric space.",
                    },
                ]
            )
            exact = r.resolve_phrase("Nat.add_comm")
            self.assertEqual(exact["status"], "resolved")
            self.assertEqual(exact["best_name"], "Nat.add_comm")

            # Phrase matching both bounded entries closely should flag ambiguity.
            amb = r.resolve_phrase("bounded set")
            self.assertEqual(amb["status"], "ambiguous")
            self.assertGreaterEqual(len(amb["candidates"]), 2)

            # Plug into gap_detector: must emit `multiple_mathlib_matches`.
            draft = parse_human_proof_offline("Every bounded set is nonempty.")
            # Override phrase to match our indexed ambiguity.
            draft.theorems[0].definitions_referenced[0].phrase = "bounded set"
            gaps = detect_gaps(draft, env_resolver=r)
            self.assertIn("multiple_mathlib_matches", {g.category for g in gaps})
            r.close()

    def test_error_triage_classification(self) -> None:
        r = EnvResolver()
        r.upsert_entries(
            [
                {
                    "name": "Nat.add_comm",
                    "kind": "theorem",
                    "module": "Init.Data.Nat.Basic",
                    "signature": "∀ n m, n + m = m + n",
                    "docstring": "",
                }
            ]
        )
        # Mechanical: missing namespace open resolved uniquely.
        t1 = triage_diagnostics(
            [LeanDiagnostic("error", 4, 2, "unknown identifier 'add_comm'")],
            header_end_line=2,
            env_resolver=r,
            retries_remaining=2,
        )
        self.assertTrue(t1.can_auto_repair)
        self.assertEqual(t1.items[0].reason_code, "missing_namespace_open")

        # Guardrail violation: error on locked header line.
        t2 = triage_diagnostics(
            [LeanDiagnostic("error", 1, 2, "type mismatch")],
            header_end_line=2,
            retries_remaining=2,
        )
        self.assertFalse(t2.can_auto_repair)
        self.assertTrue(t2.has_guardrail_violations)

        # Semantic: type mismatch inside body.
        t3 = triage_diagnostics(
            [LeanDiagnostic("error", 5, 2, "type mismatch\n  has type Nat but expected Int")],
            header_end_line=2,
            retries_remaining=2,
        )
        self.assertFalse(t3.can_auto_repair)
        self.assertTrue(t3.has_semantic_errors)

        # Exhausted retry budget escalates unsolved goal.
        t4 = triage_diagnostics(
            [LeanDiagnostic("error", 5, 2, "unsolved goals\n⊢ P")],
            header_end_line=2,
            retries_remaining=0,
        )
        self.assertFalse(t4.can_auto_repair)
        self.assertEqual(t4.items[0].escalation_category, "unjustified_step")
        r.close()

    def test_repair_loop_anti_cheat_and_mechanical_retry(self) -> None:
        draft = parse_human_proof_offline("For all n : ℕ, n = n. Proof: Apply `rfl`.")
        session = ClarificationSession(session_id="sess_rep", draft_ir=draft)
        refresh_gaps(session, include_body_gaps=True)
        synthesize_skeleton(session)

        # Anti-cheat 1: Header-lock violation.
        bad_code = "theorem foo (n : Int) : n = n := by\n  rfl\n"
        header_errors = check_header_lock_invariant(
            bad_code,
            session.header_locks,
            filename="bad_repair.lean",
        )
        self.assertTrue(header_errors)
        self.assertIn("bad_repair.lean:1:", header_errors[0])

        locked_id, lock = next(iter(session.header_locks.items()))
        binder_prefix, conclusion = lock.header_code.rsplit(":", 1)
        mutated_header = f"{binder_prefix} (extra : True) :{conclusion} := by\n  trivial\n"
        self.assertTrue(
            check_header_lock_invariant(
                mutated_header,
                {locked_id: lock},
                {locked_id: (1, 1)},
                filename="mutated.lean",
            )
        )

        # Anti-cheat 2: Unapproved sorry & axiom.
        ph_violations = check_no_unapproved_placeholders(
            {"draft_thm_1": "sorry"},
            "axiom sneaky_ax : Prop\ntheorem t : True := by sorry\n",
            session,
        )
        self.assertEqual(len(ph_violations), 2)

        # Mechanical retry: first fails with `simp made no progress`, second passes after deterministic `simp` -> `rfl`.
        fake = FakeLeanBackend([
            VerificationResult(
                success=False,
                has_errors=True,
                has_sorry=False,
                diagnostics=[LeanDiagnostic("error", 2, 2, "simp made no progress")],
                backend_name="fake",
            ),
            VerificationResult(
                success=True,
                has_errors=False,
                has_sorry=False,
                diagnostics=[],
                backend_name="fake",
            ),
        ])
        outcome = run_synthesis_and_repair(
            session,
            lean_backend=fake,
            llm_backend="none",
            max_mechanical_retries=2,
        )
        self.assertTrue(outcome["completed"])
        self.assertEqual(session.state, "COMPLETE")
        self.assertEqual(len(fake.calls), 2)
        self.assertIn("rfl", fake.calls[1])

    def test_unapproved_placeholders_do_not_create_header_repair_gap(self) -> None:
        draft = parse_human_proof_offline("For all n : ℕ, n = n.")
        session = ClarificationSession(session_id="sess_sorry_guard", draft_ir=draft)
        synthesize_skeleton(session)
        backend = FakeLeanBackend([])

        with patch("repair_loop.synthesize_theorem_body", return_value="sorry\nsorry"):
            outcome = run_synthesis_and_repair(
                session,
                lean_backend=backend,
                llm_backend="none",
            )

        self.assertEqual(outcome["reason"], "guardrail_violation")
        self.assertIn("found 2 placeholder(s)", outcome["errors"][0])
        self.assertEqual(session.state, "FAILED")
        self.assertFalse(any(g.category == "header_change_request" for g in session.gaps))
        self.assertEqual(backend.calls, [])

    def test_lsp_backend_json_rpc_framing(self) -> None:
        fake_server_code = """
import json, sys
def send(obj):
    data = json.dumps(obj).encode("utf-8")
    sys.stdout.buffer.write(f"Content-Length: {len(data)}\\r\\n\\r\\n".encode("ascii") + data)
    sys.stdout.buffer.flush()
while True:
    cl = 0
    while True:
        ln = sys.stdin.buffer.readline()
        if not ln:
            sys.exit(0)
        if ln in (b"\\r\\n", b"\\n"):
            break
        if ln.lower().startswith(b"content-length:"):
            cl = int(ln.split(b":", 1)[1].strip())
    msg = json.loads(sys.stdin.buffer.read(cl).decode("utf-8"))
    method = msg.get("method")
    if method == "initialize":
        send({"jsonrpc": "2.0", "id": msg["id"], "result": {"capabilities": {}}})
    elif method in ("textDocument/didOpen", "textDocument/didChange"):
        td = msg["params"]["textDocument"]
        uri = td["uri"]
        ver = td["version"]
        text = td.get("text") or msg["params"]["contentChanges"][0]["text"]
        diags = []
        if "sorry" in text:
            diags.append({"severity": 2, "range": {"start": {"line": 1, "character": 2}}, "message": "declaration uses 'sorry'"})
        send({"jsonrpc": "2.0", "method": "textDocument/publishDiagnostics", "params": {"uri": uri, "version": ver, "diagnostics": diags}})
    elif method == "$/lean/plainGoal":
        send({"jsonrpc": "2.0", "id": msg["id"], "result": {"rendered": "⊢ n = n"}})
    elif method == "shutdown":
        send({"jsonrpc": "2.0", "id": msg["id"], "result": None})
    elif method == "exit":
        sys.exit(0)
"""
        lsp = LeanLspBackend(server_cmd=[sys.executable, "-c", fake_server_code], fallback_to_cold=False)
        try:
            r1 = lsp.verify_code("theorem t : True := by\n  sorry\n", filename="Test.lean")
            self.assertTrue(r1.success)
            self.assertTrue(r1.has_sorry)
            self.assertEqual(r1.diagnostics[0].line, 2)
            self.assertEqual(lsp.plain_goal("Test.lean", 1, 2), "⊢ n = n")

            r2 = lsp.verify_code("theorem t : True := by\n  trivial\n", filename="Test.lean")
            self.assertTrue(r2.success)
            self.assertFalse(r2.has_sorry)
        finally:
            lsp.close()

    def test_unbound_var_gap_and_validator_hallucination_guards(self) -> None:
        from draft_ir import DraftIR, DraftTheorem
        from validator import validate_output

        # 1. Unbound variable omitted from LLM parameters must trigger missing_type AND resolve into a binder.
        draft = DraftIR(
            session_id="sess_unbound",
            source_text="For all n, 0 + n = n.",
            theorems=[
                DraftTheorem(
                    id="draft_thm_1",
                    suggested_name="zero_add_unbound",
                    parameters=[],  # LLM forgot `n`!
                    goal_expr_raw="0 + n = n",
                    goal_expr_lean="0 + n = n",
                )
            ],
        )
        session = ClarificationSession(session_id="sess_unbound", draft_ir=draft)
        refresh_gaps(session, include_body_gaps=True)
        open_gaps = session.blocking_open_gaps()
        self.assertEqual(len(open_gaps), 1)
        self.assertEqual(open_gaps[0].category, "missing_type")
        self.assertIn("n", open_gaps[0].question)

        apply_answer(session, open_gaps[0].id, "nat", include_body_gaps=True)
        code, _, _ = synthesize_skeleton(session)
        self.assertIn("(n : Nat)", code)

        # 2. Validator must reject hallucinated tactic claims and omitted theorems.
        source_ir = {
            "file": "05_term_and_tactic.lean",
            "theorems": [
                {"id": "thm_1", "name": "id_term", "type": "∀ (P : Prop), P → P", "steps": []},
                {
                    "id": "thm_2",
                    "name": "compose_tactic",
                    "type": "∀ (P Q R : Prop) (f : P → Q) (g : Q → R), P → R",
                    "steps": [
                        {"id": "thm_2.s1", "tactic_head": "intro", "tactic": "intro hp", "children": []},
                        {"id": "thm_2.s2", "tactic_head": "exact", "tactic": "exact hp", "children": []},
                    ],
                },
            ],
        }
        bad_refined = {
            "theorems": [
                {
                    "id": "thm_2",
                    "header": "compose_tactic",
                    "warnings": [],
                    "blocks": [
                        {
                            "text": "Let P Q R f g. We proceed by induction on P and close by reflexivity. [thm_2.s1] [thm_2.s2]",
                            "ir_refs": ["thm_2.s1", "thm_2.s2"],
                        }
                    ],
                }
            ]
        }
        report = validate_output(source_ir, bad_refined, mode="standard")
        self.assertFalse(report.passed)
        codes = {v.code for v in report.violations if v.severity == "error"}
        self.assertIn("missing_theorem", codes)
        self.assertIn("hallucinated_tactic", codes)


if __name__ == "__main__":
    unittest.main()
