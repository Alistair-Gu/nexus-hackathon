"""CLI driver for Phase 4 bidirectional incremental sync."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from style_memory import DEFAULT_PROFILE_PATH, apply_rule_override, load_profile, save_profile  # noqa: E402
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


def _ws_path(out_root: Path, workspace_id: str) -> Path:
    return out_root / "sync" / f"{workspace_id}.json"


def _exit_code_for_ws(ws: SyncWorkspace) -> int:
    if ws.status in ("awaiting_clarification", "conflict"):
        return 3
    if ws.status == "verification_failed":
        return 1
    return 0


def _print_summary(ws: SyncWorkspace) -> None:
    print(f"[{ws.status.upper()} | v{ws.sync_version}] Workspace `{ws.workspace_id}`")
    print(
        f"  Metrics: updated={ws.metrics.theorems_updated}, "
        f"skipped={ws.metrics.theorems_skipped}, "
        f"llm_calls={ws.metrics.llm_calls_last_sync}, "
        f"lean_checks={ws.metrics.lean_checks_last_sync}"
    )
    open_conflicts = [c for c in ws.conflicts if c.status == "open"]
    if open_conflicts:
        print(f"  Open conflicts ({len(open_conflicts)}):")
        for c in open_conflicts:
            print(f"    - {c.conflict_id} on `{c.theorem_name}` (keep_human | keep_lean | merge_manual)")
    open_gaps = [
        g
        for g in (ws.clarification_session.get("gaps") or [])
        if g.get("status") == "open" and g.get("severity") == "blocking"
    ]
    if open_gaps:
        print(f"  Open gaps ({len(open_gaps)}):")
        for g in open_gaps:
            print(f"    - {g['id']} ({g['category']}): {g['question']}")
    pending_styles = [s for s in ws.style_suggestions if s.status == "pending"]
    if pending_styles:
        print(f"  Opt-in style suggestions ({len(pending_styles)}):")
        for s in pending_styles:
            print(f"    - {s.suggestion_id}: {s.rule_key} '{s.current_value}' -> '{s.suggested_value}'")
    if ws.alerts:
        recent = ws.alerts[-5:]
        print(f"  Alerts ({len(ws.alerts)} total, showing last {len(recent)}):")
        for a in recent:
            print(f"    - [{a.code}] {a.message}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Bidirectional incremental sync CLI (Phase 4).")
    parser.add_argument("--out-root", type=Path, default=Path("output"))
    parser.add_argument("--backend", choices=("auto", "gemini", "openai", "none"), default="none")
    parser.add_argument("--model", default=None)
    parser.add_argument("--style", type=Path, default=DEFAULT_PROFILE_PATH)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Create a linked SyncWorkspace.")
    p_init.add_argument("--lean-file", type=Path, default=None)
    p_init.add_argument("--human-file", type=Path, default=None)
    p_init.add_argument("--workspace-id", type=str, default=None)
    p_init.add_argument("--project-dir", type=Path, default=None)

    p_eh = sub.add_parser("edit-human", help="Apply an edit on the Human Proof side.")
    p_eh.add_argument("workspace_id")
    p_eh.add_argument("--file", type=Path, default=None)
    p_eh.add_argument("--text", type=str, default=None)

    p_el = sub.add_parser("edit-lean", help="Apply an edit on the Lean 4 side.")
    p_el.add_argument("workspace_id")
    p_el.add_argument("--file", type=Path, default=None)
    p_el.add_argument("--text", type=str, default=None)

    p_rg = sub.add_parser("resolve-gap", help="Resolve a targeted clarification gap.")
    p_rg.add_argument("workspace_id")
    p_rg.add_argument("gap_id")
    p_rg.add_argument("answer")

    p_rc = sub.add_parser("resolve-conflict", help="Resolve a three-way sync conflict.")
    p_rc.add_argument("workspace_id")
    p_rc.add_argument("conflict_id")
    p_rc.add_argument("resolution", choices=("keep_human", "keep_lean", "merge_manual"))
    p_rc.add_argument("--manual-human", type=str, default=None)
    p_rc.add_argument("--manual-lean", type=str, default=None)

    p_st = sub.add_parser("status", help="Show workspace status and links.")
    p_st.add_argument("workspace_id")

    p_rb = sub.add_parser("rollback", help="Rollback to a prior sync_version snapshot.")
    p_rb.add_argument("workspace_id")
    p_rb.add_argument("target_version", type=int)

    p_rt = sub.add_parser("roundtrip-check", help="Audit disclosure and link alignment.")
    p_rt.add_argument("workspace_id")

    p_ss = sub.add_parser("style-suggestion", help="Accept or dismiss an opt-in style suggestion.")
    p_ss.add_argument("workspace_id")
    p_ss.add_argument("suggestion_id")
    p_ss.add_argument("action", choices=("accept", "dismiss"))

    args = parser.parse_args()
    profile = load_profile(args.style, create_if_missing=True)

    if args.cmd == "init":
        lean_txt = args.lean_file.read_text(encoding="utf-8") if args.lean_file else ""
        human_txt = args.human_file.read_text(encoding="utf-8") if args.human_file else ""
        ws = init_workspace(
            lean_text=lean_txt,
            human_text=human_txt,
            workspace_id=args.workspace_id,
            project_dir=str(args.project_dir) if args.project_dir else None,
            llm_backend=args.backend,
            model=args.model,
            profile=profile,
        )
        path = ws.save(_ws_path(args.out_root, ws.workspace_id))
        _print_summary(ws)
        print(f"  Saved: {path}")
        return _exit_code_for_ws(ws)

    path = _ws_path(args.out_root, args.workspace_id)
    if not path.exists():
        print(f"Error: workspace not found at {path}", file=sys.stderr)
        return 1
    ws = SyncWorkspace.load(path)

    if args.cmd == "edit-human":
        text = args.text if args.text is not None else args.file.read_text(encoding="utf-8")
        apply_human_edit(ws, text, llm_backend=args.backend, model=args.model, profile=profile)
    elif args.cmd == "edit-lean":
        text = args.text if args.text is not None else args.file.read_text(encoding="utf-8")
        apply_lean_edit(ws, text, llm_backend=args.backend, model=args.model, profile=profile)
    elif args.cmd == "resolve-gap":
        resolve_sync_gap(ws, args.gap_id, args.answer)
    elif args.cmd == "resolve-conflict":
        resolve_conflict(
            ws,
            args.conflict_id,
            args.resolution,
            manual_human=args.manual_human,
            manual_lean=args.manual_lean,
            llm_backend=args.backend,
            model=args.model,
            profile=profile,
        )
    elif args.cmd == "rollback":
        rollback_workspace(ws, args.target_version)
    elif args.cmd == "roundtrip-check":
        report = roundtrip_check(ws)
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0 if report["passed"] else 1
    elif args.cmd == "style-suggestion":
        sug = next((s for s in ws.style_suggestions if s.suggestion_id == args.suggestion_id), None)
        if sug is None:
            print(f"Error: style suggestion not found: {args.suggestion_id}", file=sys.stderr)
            return 1
        if args.action == "accept":
            apply_rule_override(profile, f"{sug.rule_key}={sug.suggested_value}")
            save_profile(profile, args.style)
            sug.status = "accepted"
        else:
            sug.status = "dismissed"
    elif args.cmd == "status":
        _print_summary(ws)
        return _exit_code_for_ws(ws)

    ws.save(path)
    _print_summary(ws)
    return _exit_code_for_ws(ws)


if __name__ == "__main__":
    raise SystemExit(main())
