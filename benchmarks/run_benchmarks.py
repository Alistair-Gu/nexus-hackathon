#!/usr/bin/env python3
"""Run the JSONL benchmark cases and the matching Python regression suites."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "lean_extractor" / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from gap_detector import can_synthesize, detect_gaps  # noqa: E402
from human_parser import parse_human_proof_offline  # noqa: E402


SUITE_FILES = {
    "phase2_complete": ROOT / "benchmarks" / "phase2_gap_suite" / "complete_cases.jsonl",
    "phase2_incomplete": ROOT / "benchmarks" / "phase2_gap_suite" / "incomplete_cases.jsonl",
    "phase3_synthesis": ROOT / "benchmarks" / "phase3_synthesis_suite" / "adversarial_cases.jsonl",
    "phase4_sync": ROOT / "benchmarks" / "phase4_sync_suite" / "sync_cases.jsonl",
}

REGRESSION_TESTS = {
    "header_mutation": "test_phase2_3.TestPhase3ResolverTriageAndRepair.test_repair_loop_anti_cheat_and_mechanical_retry",
    "unapproved_sorry": "test_phase2_3.TestPhase3ResolverTriageAndRepair.test_repair_loop_anti_cheat_and_mechanical_retry",
    "unapproved_axiom": "test_phase2_3.TestPhase3ResolverTriageAndRepair.test_repair_loop_anti_cheat_and_mechanical_retry",
    "semantic_type_mismatch": "test_phase2_3.TestPhase3ResolverTriageAndRepair.test_error_triage_classification",
    "mechanical_simp_to_rfl": "test_phase2_3.TestPhase3ResolverTriageAndRepair.test_repair_loop_anti_cheat_and_mechanical_retry",
    "cosmetic_edit": "test_phase4.TestPhase4DiffAndSyncEngine.test_cosmetic_edit_zero_updates_and_preserves_comments",
    "single_theorem_body_edit": "test_phase4.TestPhase4DiffAndSyncEngine.test_single_theorem_edit_skips_others_and_detects_sorry_and_axiom_drift",
    "sorry_and_axiom_drift": "test_phase4.TestPhase4DiffAndSyncEngine.test_single_theorem_edit_skips_others_and_detects_sorry_and_axiom_drift",
    "three_way_conflict": "test_phase4.TestPhase4DiffAndSyncEngine.test_three_way_conflict_pauses_and_resolves",
    "targeted_gap_and_stale_invalidation": "test_phase4.TestPhase4DiffAndSyncEngine.test_targeted_gap_and_stale_resolution_invalidation",
    "opt_in_style_suggestion": "test_phase4.TestPhase4DiffAndSyncEngine.test_opt_in_style_suggestions_and_rollback",
    "optimistic_concurrency_409": "test_phase4.TestPhase4HttpServer.test_http_api_routes_and_optimistic_concurrency",
}


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{line_number}: invalid JSON: {exc}") from exc
        if not isinstance(record, dict) or not isinstance(record.get("id"), str):
            raise ValueError(f"{path}:{line_number}: each record must be an object with a string id")
        if record["id"] in seen_ids:
            raise ValueError(f"{path}:{line_number}: duplicate case id {record['id']!r}")
        seen_ids.add(record["id"])
        records.append(record)
    if not records:
        raise ValueError(f"{path}: benchmark suite is empty")
    return records


def run_phase2_cases(
    complete_cases: list[dict[str, Any]],
    incomplete_cases: list[dict[str, Any]],
) -> int:
    for case in complete_cases:
        draft = parse_human_proof_offline(case["text"], session_id=case["id"])
        allowed, blocking = can_synthesize(detect_gaps(draft, include_body_gaps=True))
        if not allowed:
            raise AssertionError(
                f"{case['id']} should be complete; blocking gaps: "
                f"{[(gap.category, gap.question) for gap in blocking]}"
            )

    for case in incomplete_cases:
        draft = parse_human_proof_offline(case["text"], session_id=case["id"])
        allowed, blocking = can_synthesize(detect_gaps(draft, include_body_gaps=True))
        actual_categories = {gap.category for gap in blocking}
        missing = set(case["expected_categories"]) - actual_categories
        if allowed or missing:
            raise AssertionError(
                f"{case['id']} should block and include {sorted(missing)}; "
                f"got {sorted(actual_categories)}"
            )
    return len(complete_cases) + len(incomplete_cases)


def run_scenario_regressions(
    phase3_cases: list[dict[str, Any]],
    phase4_cases: list[dict[str, Any]],
) -> None:
    sys.path.insert(0, str(ROOT / "tests"))
    suite = unittest.TestSuite()
    selected: set[str] = set()
    for case in phase3_cases + phase4_cases:
        test_name = REGRESSION_TESTS.get(str(case.get("kind", "")))
        if test_name is None:
            raise ValueError(
                f"{case['id']}: no regression test is mapped for kind {case.get('kind')!r}"
            )
        if test_name not in selected:
            selected.add(test_name)
            suite.addTests(unittest.defaultTestLoader.loadTestsFromName(test_name))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)


def run_regression_suites() -> None:
    for start_dir in ("tests", "frontend"):
        subprocess.run(
            [
                sys.executable,
                "-m",
                "unittest",
                "discover",
                "-s",
                str(ROOT / start_dir),
                "-v",
            ],
            cwd=ROOT,
            check=True,
        )


def main() -> int:
    suites = {name: load_jsonl(path) for name, path in SUITE_FILES.items()}
    phase2_count = run_phase2_cases(
        suites["phase2_complete"],
        suites["phase2_incomplete"],
    )
    print(f"Phase 2 behavioral benchmarks passed: {phase2_count}")
    for name in ("phase3_synthesis", "phase4_sync"):
        print(f"{name} scenarios loaded: {len(suites[name])}")
    run_scenario_regressions(
        suites["phase3_synthesis"],
        suites["phase4_sync"],
    )
    print(
        "Scenario regressions passed; running the full backend and frontend suites."
    )
    run_regression_suites()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
