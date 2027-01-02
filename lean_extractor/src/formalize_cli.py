"""CLI driver for Phase 2 (Human -> Lean Skeleton) and Phase 3 (Full Proof Synthesis).

Supports:
  - Interactive TTY clarification prompts
  - Non-interactive batch mode (`--answers answers.json`)
  - Session persistence & resume (`--resume <session_id>`)
  - Skeleton-only mode (Phase 2 default) and `--full` mode (Phase 3)
"""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from clarification_engine import (  # noqa: E402
    apply_answer,
    escalate_semantic_error,
    format_gap_prompt,
    refresh_gaps,
)
from draft_ir import ClarificationSession, utc_now_iso  # noqa: E402
from human_parser import parse_human_proof  # noqa: E402
from skeleton_synthesizer import (  # noqa: E402
    SynthesisBlockedError,
    synthesize_skeleton,
    verify_skeleton,
)


def _session_path(out_root: Path, session_id: str) -> Path:
    return out_root / "sessions" / f"{session_id}.json"


def _load_answers_file(path: Path) -> dict[str, Any]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Answers JSON must be an object mapping gap_id -> answer.")
    return raw


def _make_session_id() -> str:
    return f"sess_{utc_now_iso()[:10].replace('-', '')}_{uuid.uuid4().hex[:6]}"


def _maybe_env_resolver(args: argparse.Namespace) -> Any | None:
    if not args.env_index:
        return None
    from env_resolver import EnvResolver  # noqa: E402

    return EnvResolver(db_path=args.env_index)


def _choose_lean_backend(args: argparse.Namespace) -> Any:
    if args.lean_backend == "lsp":
        from lean_repl import LeanLspBackend  # noqa: E402

        return LeanLspBackend(project_dir=args.project_dir)
    from lean_runner import ColdLeanBackend  # noqa: E402

    return ColdLeanBackend()


def _run_clarification_loop(
    session: ClarificationSession,
    answers: dict[str, Any] | None,
    interactive: bool,
    env_resolver: Any | None,
    include_body_gaps: bool,
) -> bool:
    """Resolve open blocking gaps; return True when all blocking gaps are cleared."""
    while True:
        blocking = session.blocking_open_gaps()
        if not blocking:
            return True
        header_gaps = [gap for gap in blocking if gap.category == "header_change_request"]
        if header_gaps and (
            answers is None
            or any(
                gap.id not in answers
                or not isinstance(answers[gap.id], dict)
                or answers[gap.id].get("kind") != "replace_header"
                for gap in header_gaps
            )
        ):
            return False

        progressed = False
        for gap in blocking:
            if answers is not None and gap.id in answers:
                ans = answers.pop(gap.id)
                try:
                    apply_answer(
                        session,
                        gap.id,
                        ans,
                        env_resolver=env_resolver,
                        include_body_gaps=include_body_gaps,
                    )
                except ValueError as exc:
                    if gap.category != "header_change_request":
                        raise
                    print(f"Invalid replacement header: {exc}", file=sys.stderr)
                    return False
                progressed = True
                break

            if interactive and sys.stdin.isatty():
                print()
                print(format_gap_prompt(gap))
                try:
                    raw = input("Your answer (number, option id, text, or 'q' to pause): ").strip()
                except EOFError:
                    return False
                if raw.lower() in ("q", "quit", "exit"):
                    return False
                apply_answer(
                    session,
                    gap.id,
                    raw,
                    env_resolver=env_resolver,
                    include_body_gaps=include_body_gaps,
                )
                progressed = True
                break

        if not progressed:
            return False


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Translate a human proof/statement into a verified Lean 4 skeleton or proof."
    )
    src_group = parser.add_mutually_exclusive_group(required=False)
    src_group.add_argument("input_file", nargs="?", type=Path, help="Path to Markdown/LaTeX or plain-text proof.")
    src_group.add_argument("--text", type=str, help="Inline statement/proof string.")
    parser.add_argument("--resume", type=str, help="Resume an existing session ID.")
    parser.add_argument("--answers", type=Path, help="JSON file mapping gap_id -> answer.")
    parser.add_argument("--no-interactive", action="store_true", help="Pause instead of prompting on stdin.")
    parser.add_argument("--full", action="store_true", help="Run Phase 3 proof body synthesis & repair loop.")
    parser.add_argument("--skip-verify", action="store_true", help="Skip running Lean compiler verification.")
    parser.add_argument(
        "--backend",
        choices=("auto", "gemini", "openai", "none"),
        default="auto",
        help="LLM backend for parsing/synthesis (default: auto).",
    )
    parser.add_argument("--model", default=None, help="Optional LLM model override.")
    parser.add_argument(
        "--lean-backend",
        choices=("cold", "lsp"),
        default="cold",
        help="Lean verification backend: cold `lake env lean --json` or warm `lake env lean --server` LSP.",
    )
    parser.add_argument("--project-dir", type=Path, default=None, help="Target Lake project directory.")
    parser.add_argument("--env-index", type=Path, default=None, help="Optional SQLite FTS5 environment index path.")
    parser.add_argument(
        "--out-root",
        type=Path,
        default=Path("output"),
        help="Root directory for sessions/ and formalize/ outputs (default: output).",
    )
    parser.add_argument("--max-repairs", type=int, default=3, help="Max mechanical repair attempts (Phase 3).")
    parser.add_argument("--max-lean-retries", type=int, default=3, help="Max Lean verification attempts (Phase 3).")
    parser.add_argument("--max-model-retries", type=int, default=1, help="Max model repair calls (Phase 3).")
    args = parser.parse_args()

    include_body_gaps = bool(args.full)
    env_resolver = _maybe_env_resolver(args)

    if args.resume:
        sess_file = _session_path(args.out_root, args.resume)
        if not sess_file.exists():
            print(f"Error: session not found at {sess_file}", file=sys.stderr)
            return 1
        session = ClarificationSession.load(sess_file)
        refresh_gaps(session, env_resolver=env_resolver, include_body_gaps=include_body_gaps)
    else:
        if args.text:
            source_text = args.text
            stem = "inline"
        elif args.input_file:
            if not args.input_file.exists():
                print(f"Error: input file not found: {args.input_file}", file=sys.stderr)
                return 1
            source_text = args.input_file.read_text(encoding="utf-8")
            stem = args.input_file.stem
        else:
            parser.error("Provide an input file, --text, or --resume <session_id>.")
            return 2

        session_id = _make_session_id()
        draft = parse_human_proof(
            source_text,
            session_id=session_id,
            backend=args.backend,
            model=args.model,
        )
        session = ClarificationSession(session_id=session_id, state="PARSING", draft_ir=draft)
        refresh_gaps(session, env_resolver=env_resolver, include_body_gaps=include_body_gaps)
        draft_path = args.out_root / "formalize" / f"{stem}.{session_id}.draft.json"
        draft_path.parent.mkdir(parents=True, exist_ok=True)
        draft_path.write_text(
            json.dumps(session.to_dict()["draft_ir"], indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    sess_file = _session_path(args.out_root, session.session_id)
    answers = _load_answers_file(args.answers) if args.answers else None
    cleared = _run_clarification_loop(
        session,
        answers=answers,
        interactive=not args.no_interactive,
        env_resolver=env_resolver,
        include_body_gaps=include_body_gaps,
    )
    session.save(sess_file)

    if not cleared:
        open_gaps = session.blocking_open_gaps()
        if any(gap.category == "header_change_request" for gap in open_gaps):
            session.save(sess_file)
            print(
                "[HEADER_REPAIR_REQUIRED] Provide an explicit replacement header in "
                "--answers JSON, or revise the original statement and start a new session."
            )
            for gap in open_gaps:
                if gap.category == "header_change_request":
                    print(format_gap_prompt(gap))
                    lock = session.header_locks.get(gap.target_ref)
                    if lock:
                        print(f"Proposed header draft: {lock.header_code}")
            return 1
        print(f"[AWAITING_CLARIFICATION] Session `{session.session_id}` paused with {len(open_gaps)} open gap(s):")
        for g in open_gaps:
            print(format_gap_prompt(g))
            print()
        print(f"Session saved to: {sess_file}")
        print(f"Resume with: python3 lean_extractor/src/formalize_cli.py --resume {session.session_id} --answers <answers.json>")
        return 3

    # Phase 2: Synthesize & verify Lean theorem skeleton.
    skel_path = args.out_root / "formalize" / f"{session.session_id}.skeleton.lean"
    try:
        skeleton_code, _, _ = synthesize_skeleton(session, out_path=skel_path)
    except SynthesisBlockedError as exc:
        print(f"Blocked: {exc}", file=sys.stderr)
        session.save(sess_file)
        return 3

    lean_backend = None
    try:
        if not args.skip_verify:
            lean_backend = _choose_lean_backend(args)
            ver = verify_skeleton(
                session,
                backend=lean_backend,
                project_dir=args.project_dir,
                filename=skel_path.name,
            )
            if not ver.success:
                err_msgs = "\n".join(d.message for d in ver.diagnostics if d.severity == "error")
                escalate_semantic_error(
                    session,
                    f"Skeleton header failed Lean verification:\n{err_msgs}",
                    target_ref=session.draft_ir.theorems[0].id if session.draft_ir.theorems else "draft_thm_1",
                    category="header_change_request",
                )
                session.save(sess_file)
                print(f"[HEADER_FAILED] Errors during Lean verification:\n{err_msgs}")
                failed_thm_id = session.draft_ir.theorems[0].id if session.draft_ir.theorems else ""
                lock = session.header_locks.get(failed_thm_id)
                if lock:
                    print(f"Proposed header draft: {lock.header_code}")
                print("Revise the draft above and resume with an explicit replacement header in --answers JSON.")
                print(f"Session saved to: {sess_file}")
                return 1
        else:
            session.state = "HEADER_VERIFIED"

        session.save(sess_file)
        if not args.full:
            print(f"[{session.state}] Session `{session.session_id}`")
            print(f"  Skeleton: {skel_path}")
            print(f"  Session:  {sess_file}")
            print("  NOTE: Skeleton contains `sorry` placeholder body (Phase 2 output).")
            return 0

        # Phase 3: Full proof synthesis & bounded repair loop.
        from repair_loop import run_synthesis_and_repair  # noqa: E402

        proof_path = args.out_root / "formalize" / f"{session.session_id}.proof.lean"
        if lean_backend is None:
            lean_backend = _choose_lean_backend(args)
        outcome = run_synthesis_and_repair(
            session,
            lean_backend=lean_backend,
            env_resolver=env_resolver,
            llm_backend=args.backend,
            model=args.model,
            project_dir=args.project_dir,
            out_path=proof_path,
            max_lean_retries=args.max_lean_retries,
            max_model_retries=args.max_model_retries,
            skip_verify=args.skip_verify,
        )
        session.save(sess_file)
        print(f"[{session.state}] Session `{session.session_id}`")
        print(f"  Proof:   {proof_path}")
        print(f"  Session: {sess_file}")
        if session.approved_sorry_steps:
            print(f"  WARNING: User-approved `sorry` step(s): {', '.join(session.approved_sorry_steps)}")
        if session.approved_axioms:
            print(f"  WARNING: User-approved axiom(s): {', '.join(a.name for a in session.approved_axioms)}")
        return 0 if outcome.get("completed") else 3
    finally:
        if lean_backend is not None:
            lean_backend.close()
        if env_resolver is not None:
            env_resolver.close()


if __name__ == "__main__":
    raise SystemExit(main())
