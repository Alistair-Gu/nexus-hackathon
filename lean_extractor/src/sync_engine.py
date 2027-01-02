"""Incremental bidirectional sync engine for Phase 4 (Lean 4 <-> Human Proof)."""

from __future__ import annotations

import re
import time
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Any

from clarification_engine import apply_answer
from draft_ir import (
    ClarificationSession,
    TextSpan,
    session_from_dict,
    utc_now_iso,
)
from gap_detector import can_synthesize, detect_gaps
from human_parser import normalize_math_text, parse_human_proof
from lean_runner import LeanBackend
from skeleton_synthesizer import build_theorem_header
from style_memory import StyleProfile, default_profile
from sync_diff import (
    detect_three_way_conflict,
    diff_human_blocks,
    diff_lean_blocks,
    extract_axiom_deps_heuristic,
    has_semantic_sorry,
    split_human_theorems,
    split_lean_theorems,
    splice_human_theorem,
    splice_lean_theorem,
)
from sync_ir import (
    StyleSuggestion,
    SyncAlert,
    SyncConflict,
    SyncLink,
    SyncMetrics,
    SyncWorkspace,
    WorkspaceSnapshot,
    hash_human_semantic,
    hash_lean_semantic,
    sha256_text,
)


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


def _snapshot(ws: SyncWorkspace, reason: str, max_snapshots: int = 20) -> None:
    ws.snapshots.append(
        WorkspaceSnapshot(
            sync_version=ws.sync_version,
            human_text=ws.human_text,
            lean_text=ws.lean_text,
            links=[asdict(l) for l in ws.links],
            reason=reason,
        )
    )
    if len(ws.snapshots) > max_snapshots:
        ws.snapshots = ws.snapshots[-max_snapshots:]


def _add_alert(
    ws: SyncWorkspace,
    code: str,
    severity: str,
    message: str,
    theorem_name: str | None = None,
) -> None:
    ws.alerts.append(
        SyncAlert(
            alert_id=_new_id("alert"),
            code=code,
            severity=severity,
            theorem_name=theorem_name,
            message=message,
        )
    )


def _link_by_name(ws: SyncWorkspace, name: str) -> SyncLink | None:
    for link in ws.links:
        if link.theorem_name == name:
            return link
    return None


def _recompute_workspace_status(ws: SyncWorkspace) -> None:
    if any(c.status == "open" for c in ws.conflicts):
        ws.status = "conflict"
    elif any(l.status == "awaiting_clarification" for l in ws.links):
        ws.status = "awaiting_clarification"
    elif any(l.status == "verification_failed" for l in ws.links):
        ws.status = "verification_failed"
    else:
        ws.status = "synced"


def _render_lean_block_human_fallback(name: str, lean_block: str, full_lean_text: str) -> str:
    """Deterministic single-theorem Markdown prose when no LLM backend is configured."""
    lines = [f"## Theorem `{name}`"]
    if has_semantic_sorry(lean_block):
        lines.append("- **WARNING:** Contains `sorry` / `admit` (incomplete proof).")
    custom_axioms = extract_axiom_deps_heuristic(lean_block, full_lean_text)
    if custom_axioms:
        lines.append(f"- **WARNING:** Depends on non-standard axiom(s): {', '.join(custom_axioms)}.")
    header, _, body = lean_block.partition(":=")
    lines.append(f"Statement: `{header.strip()}`")
    body_clean = body.strip()
    if body_clean.startswith("by"):
        body_clean = body_clean[2:].strip()
    if body_clean:
        lines.append("Proof:")
        for ln in body_clean.splitlines():
            s = ln.strip()
            if s:
                lines.append(f"- `{s}`")
    return "\n".join(lines)


def _translate_single_lean_block(
    name: str,
    lean_block: str,
    full_lean_text: str,
    llm_backend: str,
    model: str | None,
    profile: StyleProfile,
) -> tuple[str, int]:
    """Translate a single Lean theorem block to Markdown prose. Returns `(text, llm_calls)`."""
    if llm_backend == "none":
        return _render_lean_block_human_fallback(name, lean_block, full_lean_text), 0

    from llm_client import LLMNotConfiguredError, call_llm_text, choose_backend

    chosen = choose_backend(llm_backend)
    if chosen == "none":
        return _render_lean_block_human_fallback(name, lean_block, full_lean_text), 0

    system_prompt = (
        "You translate a single Lean 4 theorem into faithful textbook Markdown prose.\n"
        f"Style: layout={profile.layout}, exposition_order={profile.exposition_order}.\n"
        "Strict rules: start with `## Theorem `<name>``, never drop hypotheses, "
        "and prominently flag `sorry`, `admit`, or custom axioms."
    )
    custom_axioms = extract_axiom_deps_heuristic(lean_block, full_lean_text)
    user_prompt = (
        f"Theorem name: {name}\n"
        f"Custom axioms used: {custom_axioms}\n"
        f"Lean code:\n```lean\n{lean_block}\n```\n"
    )
    try:
        text = call_llm_text(system_prompt, user_prompt, backend=chosen, model=model)
        return text.strip(), 1
    except (LLMNotConfiguredError, Exception):
        return _render_lean_block_human_fallback(name, lean_block, full_lean_text), 1


def _detect_opt_in_style_suggestions(
    ws: SyncWorkspace,
    old_human: str,
    new_human: str,
    profile: StyleProfile,
) -> None:
    """Delegate to `style_memory.suggest_style_updates` if available, keeping edits opt-in."""
    try:
        from style_memory import suggest_style_updates
    except ImportError:
        return
    new_suggestions = suggest_style_updates(old_human, new_human, profile)
    existing_keys = {(s.rule_key, s.suggested_value) for s in ws.style_suggestions}
    for sug in new_suggestions:
        key = (sug["rule_key"], sug["suggested_value"])
        if key not in existing_keys:
            ws.style_suggestions.append(
                StyleSuggestion(
                    suggestion_id=_new_id("style"),
                    rule_key=sug["rule_key"],
                    current_value=sug["current_value"],
                    suggested_value=sug["suggested_value"],
                    evidence=sug["evidence"],
                    status="pending",
                )
            )
            existing_keys.add(key)


def _get_or_create_session(ws: SyncWorkspace) -> ClarificationSession:
    if ws.clarification_session:
        return session_from_dict(ws.clarification_session)
    return ClarificationSession(session_id=f"sess_{ws.workspace_id}", state="PARSING")


def _invalidate_stale_gaps(
    session: ClarificationSession,
    theorem_id: str,
    old_trigger_map: dict[str, str],
    new_trigger_map: dict[str, str],
    ws: SyncWorkspace,
    theorem_name: str,
) -> None:
    """Drop resolved gaps whose underlying trigger changed or disappeared."""
    kept = []
    for g in session.gaps:
        if g.dedup_key.startswith(f"{theorem_id}:") and g.status == "resolved":
            old_hash = old_trigger_map.get(g.dedup_key)
            new_hash = new_trigger_map.get(g.dedup_key)
            if old_hash is not None and old_hash != new_hash:
                _add_alert(
                    ws,
                    code="stale_resolution",
                    severity="warning",
                    theorem_name=theorem_name,
                    message=(
                        f"Previously resolved gap `{g.id}` ({g.category}) became stale "
                        f"after editing `{theorem_name}` and must be re-confirmed."
                    ),
                )
                continue
        kept.append(g)
    session.gaps = kept


def init_workspace(
    lean_text: str = "",
    human_text: str = "",
    workspace_id: str | None = None,
    project_dir: str | None = None,
    llm_backend: str = "none",
    model: str | None = None,
    profile: StyleProfile | None = None,
) -> SyncWorkspace:
    """Initialize a linked `SyncWorkspace` from a Lean file and/or Human proof."""
    ws_id = workspace_id or _new_id("sync")
    active_profile = profile or default_profile()
    ws = SyncWorkspace(
        workspace_id=ws_id,
        sync_version=1,
        project_dir=project_dir,
        lean_text=lean_text,
        human_text=human_text,
    )

    llm_calls = 0
    if lean_text and not human_text:
        lean_blocks = split_lean_theorems(lean_text)
        human_parts: list[str] = []
        for idx, lb in enumerate(lean_blocks, start=1):
            h_txt, calls = _translate_single_lean_block(
                lb.name, lb.text, lean_text, llm_backend, model, active_profile
            )
            llm_calls += calls
            human_parts.append(h_txt)
            ws.cached_refined_by_thm[lb.name] = {"text": h_txt, "lean_hash": lb.semantic_hash}
        ws.human_text = "\n\n".join(human_parts) + ("\n" if human_parts else "")

    lean_blocks = split_lean_theorems(ws.lean_text)
    human_blocks = split_human_theorems(ws.human_text)
    h_by_name = {hb.name: hb for hb in human_blocks}

    for idx, lb in enumerate(lean_blocks, start=1):
        hb = h_by_name.get(lb.name) or (human_blocks[idx - 1] if idx - 1 < len(human_blocks) else None)
        ws.links.append(
            SyncLink(
                link_id=f"link_{idx}",
                theorem_name=lb.name,
                human_node_id=hb.name if hb else f"draft_thm_{idx}",
                lean_node_id=f"thm_{idx}",
                human_span=hb.span if hb else TextSpan(),
                lean_span=lb.span,
                base_human_hash=hb.semantic_hash if hb else "",
                base_lean_hash=lb.semantic_hash,
                base_header_hash=lb.header_hash,
                status="synced",
            )
        )

    ws.base_lean_text = ws.lean_text
    ws.base_human_text = ws.human_text
    ws.metrics = SyncMetrics(
        llm_calls_last_sync=llm_calls,
        theorems_updated=len(ws.links),
        theorems_skipped=0,
    )
    _snapshot(ws, reason="init")
    _recompute_workspace_status(ws)
    return ws


def apply_lean_edit(
    ws: SyncWorkspace,
    new_lean_text: str,
    llm_backend: str = "none",
    model: str | None = None,
    profile: StyleProfile | None = None,
    lean_backend: LeanBackend | None = None,
) -> SyncWorkspace:
    """Incrementally sync edits made in the Lean 4 pane into the Human Proof pane."""
    t0 = time.perf_counter()
    active_profile = profile or default_profile()
    deltas = diff_lean_blocks(ws.lean_text, new_lean_text)
    new_lean_blocks = {b.name: b for b in split_lean_theorems(new_lean_text)}
    curr_human_blocks = {b.name: b for b in split_human_theorems(ws.human_text)}
    base_lean_blocks = {b.name: b for b in split_lean_theorems(ws.base_lean_text)}

    llm_calls = 0
    lean_checks = 0
    skipped = 0
    updated = 0
    updated_human = ws.human_text
    verification_result = None
    any_verification_failed = False

    for delta in deltas:
        link = _link_by_name(ws, delta.name)
        if delta.change_kind == "unchanged":
            skipped += 1
            continue

        if delta.change_kind == "cosmetic_edit":
            if link is not None and delta.new_span is not None:
                link.lean_span = delta.new_span
            skipped += 1
            continue

        if delta.change_kind == "deleted":
            if link is not None:
                _add_alert(ws, "header_weakened", "warning", f"Theorem `{delta.name}` was deleted from Lean.", delta.name)
                ws.links = [l for l in ws.links if l.theorem_name != delta.name]
            updated += 1
            continue

        new_lb = new_lean_blocks[delta.name]
        # Three-way conflict check: did Human ALSO change this theorem since base snapshot?
        curr_hb = curr_human_blocks.get(delta.name)
        if (
            link is not None
            and curr_hb is not None
            and detect_three_way_conflict(
                link.base_human_hash,
                curr_hb.semantic_hash,
                link.base_lean_hash,
                new_lb.semantic_hash,
            )
        ):
            link.status = "conflict"
            base_lb = base_lean_blocks.get(delta.name)
            ws.conflicts.append(
                SyncConflict(
                    conflict_id=_new_id("conflict"),
                    link_id=link.link_id,
                    theorem_name=delta.name,
                    base_human_block=next((b.text for b in split_human_theorems(ws.base_human_text) if b.name == delta.name), ""),
                    human_block=curr_hb.text,
                    base_lean_block=base_lb.text if base_lb else "",
                    lean_block=new_lb.text,
                )
            )
            _add_alert(
                ws,
                "conflict_detected",
                "warning",
                f"Both Human and Lean sides modified `{delta.name}` since the last sync; choose how to resolve.",
                delta.name,
            )
            continue

        # Drift alerts for sorry / custom axioms / header changes.
        old_sorry = has_semantic_sorry(delta.old_text) if delta.old_text else False
        new_sorry = has_semantic_sorry(new_lb.text)
        if new_sorry and not old_sorry:
            _add_alert(
                ws,
                "sorry_introduced",
                "warning",
                f"Edit introduced `sorry`/`admit` in theorem `{delta.name}`.",
                delta.name,
            )
        old_axioms = set(extract_axiom_deps_heuristic(delta.old_text, ws.lean_text)) if delta.old_text else set()
        new_axioms = set(extract_axiom_deps_heuristic(new_lb.text, new_lean_text))
        added_axioms = sorted(new_axioms - old_axioms)
        if added_axioms:
            _add_alert(
                ws,
                "custom_axiom_introduced",
                "warning",
                f"Theorem `{delta.name}` now depends on custom axiom(s): {', '.join(added_axioms)}.",
                delta.name,
            )
        if delta.change_kind == "header_edit":
            _add_alert(
                ws,
                "header_weakened",
                "warning",
                f"Theorem header changed for `{delta.name}`; previous HeaderLock invalidated.",
                delta.name,
            )

        # Optional live Lean verification on the updated theorem file (run once per edit).
        if lean_backend is not None:
            if verification_result is None:
                verification_result = lean_backend.verify_code(
                    new_lean_text,
                    filename="SyncCheck.lean",
                    project_dir=Path(ws.project_dir) if ws.project_dir else None,
                )
                lean_checks += 1
            if not verification_result.success:
                err_msg = "\n".join(d.message for d in verification_result.diagnostics if d.severity == "error")
                _add_alert(ws, "verification_error", "error", f"Lean error in `{delta.name}`: {err_msg}", delta.name)
                if link is not None:
                    link.status = "verification_failed"
                any_verification_failed = True
                continue

        # Incrementally re-translate ONLY this changed/added theorem.
        h_text, calls = _translate_single_lean_block(
            delta.name, new_lb.text, new_lean_text, llm_backend, model, active_profile
        )
        llm_calls += calls
        updated_human, _ = splice_human_theorem(updated_human, delta.name, h_text)
        ws.cached_refined_by_thm[delta.name] = {"text": h_text, "lean_hash": new_lb.semantic_hash}

        new_hb = next((b for b in split_human_theorems(updated_human) if b.name == delta.name), None)
        if link is None:
            link = SyncLink(
                link_id=f"link_{len(ws.links) + 1}",
                theorem_name=delta.name,
                human_node_id=delta.name,
                lean_node_id=f"thm_{len(ws.links) + 1}",
            )
            ws.links.append(link)
        link.lean_span = new_lb.span
        link.human_span = new_hb.span if new_hb else TextSpan()
        link.base_lean_hash = new_lb.semantic_hash
        link.base_header_hash = new_lb.header_hash
        link.base_human_hash = new_hb.semantic_hash if new_hb else hash_human_semantic(h_text)
        link.status = "synced"
        link.last_synced_at = utc_now_iso()
        updated += 1

    ws.lean_text = new_lean_text
    ws.human_text = updated_human
    if not any_verification_failed and not any(c.status == "open" for c in ws.conflicts):
        ws.base_lean_text = new_lean_text
        ws.base_human_text = updated_human

    ws.sync_version += 1
    ws.metrics = SyncMetrics(
        llm_calls_last_sync=llm_calls,
        lean_checks_last_sync=lean_checks,
        theorems_skipped=skipped,
        theorems_updated=updated,
        last_sync_elapsed_s=time.perf_counter() - t0,
    )
    _recompute_workspace_status(ws)
    _snapshot(ws, reason="lean_edit")
    return ws


def apply_human_edit(
    ws: SyncWorkspace,
    new_human_text: str,
    llm_backend: str = "none",
    model: str | None = None,
    profile: StyleProfile | None = None,
    env_resolver: Any | None = None,
    include_body_gaps: bool = False,
) -> SyncWorkspace:
    """Incrementally sync edits made in the Human Proof pane into Lean 4.

    Triggers targeted clarification prompts ONLY on the modified theorem(s)
    when new or invalidated blocking gaps appear, leaving untouched theorems
    and comments byte-for-byte intact.
    """
    t0 = time.perf_counter()
    active_profile = profile or default_profile()
    old_human_text = ws.human_text
    _detect_opt_in_style_suggestions(ws, old_human_text, new_human_text, active_profile)

    deltas = diff_human_blocks(old_human_text, new_human_text)
    curr_lean_blocks = {b.name: b for b in split_lean_theorems(ws.lean_text)}
    base_lean_blocks = {b.name: b for b in split_lean_theorems(ws.base_lean_text)}
    base_human_blocks = {b.name: b for b in split_human_theorems(ws.base_human_text)}
    session = _get_or_create_session(ws)

    llm_calls = 0
    skipped = 0
    updated = 0
    updated_lean = ws.lean_text

    for delta in deltas:
        link = _link_by_name(ws, delta.name)
        if delta.change_kind == "unchanged":
            skipped += 1
            continue
        if delta.change_kind == "cosmetic_edit":
            if link is not None and delta.new_span is not None:
                link.human_span = delta.new_span
            skipped += 1
            continue
        if delta.change_kind == "deleted":
            _add_alert(ws, "header_weakened", "warning", f"Theorem `{delta.name}` was deleted from Human Proof.", delta.name)
            updated += 1
            continue

        new_h_hash = hash_human_semantic(delta.new_text)
        curr_lb = curr_lean_blocks.get(delta.name)
        if (
            link is not None
            and curr_lb is not None
            and detect_three_way_conflict(
                link.base_human_hash,
                new_h_hash,
                link.base_lean_hash,
                curr_lb.semantic_hash,
            )
        ):
            link.status = "conflict"
            base_lb = base_lean_blocks.get(delta.name)
            base_hb = base_human_blocks.get(delta.name)
            ws.conflicts.append(
                SyncConflict(
                    conflict_id=_new_id("conflict"),
                    link_id=link.link_id,
                    theorem_name=delta.name,
                    base_human_block=base_hb.text if base_hb else "",
                    human_block=delta.new_text,
                    base_lean_block=base_lb.text if base_lb else "",
                    lean_block=curr_lb.text,
                )
            )
            _add_alert(
                ws,
                "conflict_detected",
                "warning",
                f"Both Human and Lean sides modified `{delta.name}` since the last sync; choose how to resolve.",
                delta.name,
            )
            continue

        # Parse ONLY the changed theorem fragment.
        draft_frag = parse_human_proof(
            delta.new_text,
            session_id=session.session_id,
            source_format=ws.human_source_format,
            backend=llm_backend,
            model=model,
        )
        if llm_backend != "none":
            llm_calls += 1
        if not draft_frag.theorems:
            continue
        thm = draft_frag.theorems[0]
        thm.suggested_name = delta.name
        thm_id = link.human_node_id if link else delta.name
        thm.id = thm_id

        # Targeted stale-gap invalidation based on denominator / trigger hash changes.
        old_triggers = {
            g.dedup_key: sha256_text(g.trigger_text)
            for g in session.gaps
            if g.dedup_key.startswith(f"{thm_id}:")
        }
        provisional_gaps = detect_gaps(
            draft_frag,
            existing_gaps=[],
            env_resolver=env_resolver,
            include_body_gaps=include_body_gaps,
        )
        new_triggers = {
            g.dedup_key: sha256_text(g.trigger_text)
            for g in provisional_gaps
            if g.dedup_key.startswith(f"{thm_id}:")
        }
        _invalidate_stale_gaps(session, thm_id, old_triggers, new_triggers, ws, delta.name)

        session.gaps = detect_gaps(
            draft_frag,
            existing_gaps=session.gaps,
            env_resolver=env_resolver,
            include_body_gaps=include_body_gaps,
        )
        # Update draft_ir slot for this theorem.
        existing_thms = [t for t in session.draft_ir.theorems if t.id != thm_id]
        existing_thms.append(thm)
        session.draft_ir.theorems = existing_thms

        allowed, blocking = can_synthesize(
            [g for g in session.gaps if g.dedup_key.startswith(f"{thm_id}:")]
        )
        if link is None:
            link = SyncLink(
                link_id=f"link_{len(ws.links) + 1}",
                theorem_name=delta.name,
                human_node_id=thm_id,
                lean_node_id=f"thm_{len(ws.links) + 1}",
            )
            ws.links.append(link)
        link.human_span = delta.new_span or TextSpan()

        if not allowed:
            link.status = "awaiting_clarification"
            session.state = "AWAITING_USER_CLARIFICATION"
            updated += 1
            continue

        # Gap-free: synthesize header (+ sorry body) and splice in place.
        header, _, _ = build_theorem_header(thm)
        new_lean_block = f"{header} := by\n  sorry"
        updated_lean, _ = splice_lean_theorem(updated_lean, delta.name, new_lean_block)
        _add_alert(
            ws,
            "sorry_introduced",
            "warning",
            f"Updated Lean skeleton for `{delta.name}` uses `sorry` until proof synthesis runs.",
            delta.name,
        )
        new_lb = next((b for b in split_lean_theorems(updated_lean) if b.name == delta.name), None)
        link.lean_span = new_lb.span if new_lb else TextSpan()
        link.base_human_hash = new_h_hash
        link.base_lean_hash = new_lb.semantic_hash if new_lb else hash_lean_semantic(new_lean_block)
        link.base_header_hash = new_lb.header_hash if new_lb else ""
        link.status = "synced"
        link.last_synced_at = utc_now_iso()
        updated += 1

    ws.human_text = new_human_text
    ws.lean_text = updated_lean
    ws.clarification_session = session.to_dict()
    if not any(c.status == "open" for c in ws.conflicts) and not any(
        l.status == "awaiting_clarification" for l in ws.links
    ):
        ws.base_human_text = new_human_text
        ws.base_lean_text = updated_lean

    ws.sync_version += 1
    ws.metrics = SyncMetrics(
        llm_calls_last_sync=llm_calls,
        theorems_skipped=skipped,
        theorems_updated=updated,
        last_sync_elapsed_s=time.perf_counter() - t0,
    )
    _recompute_workspace_status(ws)
    _snapshot(ws, reason="human_edit")
    return ws


def resolve_sync_gap(
    ws: SyncWorkspace,
    gap_id: str,
    answer: str | dict[str, Any],
    env_resolver: Any | None = None,
    include_body_gaps: bool = False,
) -> SyncWorkspace:
    """Resolve a targeted sync clarification gap and splice the theorem if unblocked."""
    session = _get_or_create_session(ws)
    apply_answer(
        session,
        gap_id,
        answer,
        env_resolver=env_resolver,
        include_body_gaps=include_body_gaps,
    )
    ws.clarification_session = session.to_dict()

    for thm in session.draft_ir.theorems:
        thm_blocking = [
            g
            for g in session.gaps
            if g.status == "open"
            and g.severity == "blocking"
            and g.dedup_key.startswith(f"{thm.id}:")
        ]
        link = _link_by_name(ws, thm.suggested_name)
        if not thm_blocking and link is not None and link.status == "awaiting_clarification":
            header, _, _ = build_theorem_header(thm)
            new_lean_block = f"{header} := by\n  sorry"
            ws.lean_text, _ = splice_lean_theorem(ws.lean_text, thm.suggested_name, new_lean_block)
            new_lb = next((b for b in split_lean_theorems(ws.lean_text) if b.name == thm.suggested_name), None)
            new_hb = next((b for b in split_human_theorems(ws.human_text) if b.name == thm.suggested_name), None)
            link.lean_span = new_lb.span if new_lb else TextSpan()
            link.base_lean_hash = new_lb.semantic_hash if new_lb else hash_lean_semantic(new_lean_block)
            link.base_header_hash = new_lb.header_hash if new_lb else ""
            if new_hb:
                link.base_human_hash = new_hb.semantic_hash
            link.status = "synced"
            link.last_synced_at = utc_now_iso()

    if not any(l.status == "awaiting_clarification" for l in ws.links) and not any(
        c.status == "open" for c in ws.conflicts
    ):
        ws.base_human_text = ws.human_text
        ws.base_lean_text = ws.lean_text

    ws.sync_version += 1
    _recompute_workspace_status(ws)
    _snapshot(ws, reason=f"resolve_gap:{gap_id}")
    return ws


def resolve_conflict(
    ws: SyncWorkspace,
    conflict_id: str,
    resolution: str,
    manual_human: str | None = None,
    manual_lean: str | None = None,
    llm_backend: str = "none",
    model: str | None = None,
    profile: StyleProfile | None = None,
) -> SyncWorkspace:
    """Resolve an open three-way conflict (`keep_human`, `keep_lean`, or `merge_manual`)."""
    conflict = next((c for c in ws.conflicts if c.conflict_id == conflict_id), None)
    if conflict is None:
        raise KeyError(f"Unknown conflict_id: {conflict_id!r}")
    if resolution not in ("keep_human", "keep_lean", "merge_manual"):
        raise ValueError(f"Invalid conflict resolution: {resolution!r}")

    active_profile = profile or default_profile()
    link = _link_by_name(ws, conflict.theorem_name)

    if resolution == "keep_lean":
        h_text, _ = _translate_single_lean_block(
            conflict.theorem_name, conflict.lean_block, ws.lean_text, llm_backend, model, active_profile
        )
        ws.human_text, _ = splice_human_theorem(ws.human_text, conflict.theorem_name, h_text)
        ws.lean_text, _ = splice_lean_theorem(ws.lean_text, conflict.theorem_name, conflict.lean_block)
    elif resolution == "keep_human":
        ws.human_text, _ = splice_human_theorem(ws.human_text, conflict.theorem_name, conflict.human_block)
        # Re-mark as awaiting clarification until parsed cleanly (never guess!).
        if link is not None:
            link.status = "human_dirty"
    else:
        if manual_human is None or manual_lean is None:
            raise ValueError("`merge_manual` requires both `manual_human` and `manual_lean`.")
        ws.human_text, _ = splice_human_theorem(ws.human_text, conflict.theorem_name, manual_human)
        ws.lean_text, _ = splice_lean_theorem(ws.lean_text, conflict.theorem_name, manual_lean)

    conflict.status = "resolved"
    conflict.resolution = resolution
    conflict.resolved_at = utc_now_iso()

    if link is not None:
        lb = next((b for b in split_lean_theorems(ws.lean_text) if b.name == conflict.theorem_name), None)
        hb = next((b for b in split_human_theorems(ws.human_text) if b.name == conflict.theorem_name), None)
        if lb:
            link.lean_span = lb.span
            link.base_lean_hash = lb.semantic_hash
            link.base_header_hash = lb.header_hash
        if hb:
            link.human_span = hb.span
            link.base_human_hash = hb.semantic_hash
        if resolution != "keep_human":
            link.status = "synced"
        link.last_synced_at = utc_now_iso()

    if not any(c.status == "open" for c in ws.conflicts):
        ws.base_human_text = ws.human_text
        ws.base_lean_text = ws.lean_text

    ws.sync_version += 1
    _recompute_workspace_status(ws)
    _snapshot(ws, reason=f"resolve_conflict:{conflict_id}:{resolution}")
    return ws


def rollback_workspace(ws: SyncWorkspace, target_sync_version: int) -> SyncWorkspace:
    """Restore human/lean texts and links from a stored snapshot."""
    snap = next((s for s in ws.snapshots if s.sync_version == target_sync_version), None)
    if snap is None:
        raise KeyError(f"Snapshot for sync_version={target_sync_version} not found.")
    ws.human_text = snap.human_text
    ws.lean_text = snap.lean_text
    ws.base_human_text = snap.human_text
    ws.base_lean_text = snap.lean_text
    ws.conflicts = []
    from sync_ir import _sync_link_from_dict

    ws.links = [_sync_link_from_dict(l) for l in snap.links]
    ws.sync_version += 1
    _recompute_workspace_status(ws)
    _snapshot(ws, reason=f"rollback_to_v{target_sync_version}")
    return ws


def _top_level_header_conclusion(header: str) -> tuple[str, list[tuple[str, str]]]:
    """Extract a theorem conclusion and proposition-like named binders."""
    depth = 0
    colons: list[int] = []
    for index, char in enumerate(header):
        if char in "([{":
            depth += 1
        elif char in ")]}" and depth:
            depth -= 1
        elif char == ":" and depth == 0:
            colons.append(index)
    if not colons:
        return "", []

    conclusion = header[colons[-1] + 1 :].strip()
    binders: list[tuple[str, str]] = []
    prop_names: set[str] = set()
    binder_re = re.compile(r"[\(\{\[]\s*([A-Za-z_][A-Za-z0-9_']*)\s*:\s*([^()\[\]{}]+)[)\]}]")
    for match in binder_re.finditer(header[: colons[-1]]):
        if match.group(2).strip() == "Prop":
            prop_names.add(match.group(1))
    proposition_re = re.compile(r"(?:=|≠|≤|≥|<|>|∧|∨|→|↔|¬|\bTrue\b|\bFalse\b)")
    for match in binder_re.finditer(header[: colons[-1]]):
        name, type_expr = match.group(1), match.group(2).strip()
        named_hypothesis = re.fullmatch(
            r"h(?:\d+|_[A-Za-z0-9_']+|[A-Z][A-Za-z0-9_']*|p|q|r|s|t|x|y|z)?",
            name,
        ) is not None
        if (
            type_expr != "Prop"
            and (
                named_hypothesis
                or type_expr in prop_names
                or proposition_re.search(type_expr)
            )
        ):
            binders.append((name, type_expr))
    return conclusion, binders


def _human_text_contains_expression(human_text: str, expression: str) -> bool:
    human = re.sub(r"[\s`$]", "", normalize_math_text(human_text)).lower()
    expected = re.sub(r"[\s`$]", "", normalize_math_text(expression)).lower()
    if not expected:
        return True
    if re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_']*", expected):
        return re.search(rf"\b{re.escape(expected)}\b", normalize_math_text(human_text), re.IGNORECASE) is not None
    return expected in human


def roundtrip_check(ws: SyncWorkspace) -> dict[str, Any]:
    """Audit linked theorem statements, hypotheses, and sorry/axiom disclosure."""
    lean_map = {b.name: b for b in split_lean_theorems(ws.lean_text)}
    human_map = {b.name: b for b in split_human_theorems(ws.human_text)}
    issues: list[dict[str, str]] = []

    for name, lb in lean_map.items():
        hb = human_map.get(name)
        if hb is None:
            issues.append({"code": "missing_human_block", "theorem": name, "message": f"Lean theorem `{name}` has no linked Human block."})
            continue
        conclusion, hypotheses = _top_level_header_conclusion(lb.header_text)
        if conclusion and not _human_text_contains_expression(hb.text, conclusion):
            issues.append(
                {
                    "code": "conclusion_not_disclosed",
                    "theorem": name,
                    "message": f"Human block for `{name}` does not explicitly preserve Lean conclusion `{conclusion}`.",
                }
            )
        for hyp_name, hyp_type in hypotheses:
            if not _human_text_contains_expression(hb.text, hyp_type):
                issues.append(
                    {
                        "code": "hypothesis_not_disclosed",
                        "theorem": name,
                        "message": (
                            f"Human block for `{name}` does not explicitly preserve Lean hypothesis "
                            f"`{hyp_name} : {hyp_type}`."
                        ),
                    }
                )
        if has_semantic_sorry(lb.text) and not re.search(r"\b(sorry|admit|open obligation|incomplete)\b", hb.text, re.IGNORECASE):
            issues.append({"code": "undisclosed_sorry", "theorem": name, "message": f"Lean theorem `{name}` contains `sorry`/`admit` undisclosed in Human text."})
        for ax in extract_axiom_deps_heuristic(lb.text, ws.lean_text):
            if ax.lower() not in hb.text.lower():
                issues.append({"code": "undisclosed_axiom", "theorem": name, "message": f"Lean theorem `{name}` uses custom axiom `{ax}` undisclosed in Human text."})

    for name in human_map:
        if name not in lean_map:
            issues.append({"code": "missing_lean_block", "theorem": name, "message": f"Human theorem `{name}` has no linked Lean theorem."})

    return {
        "workspace_id": ws.workspace_id,
        "passed": len(issues) == 0,
        "issue_count": len(issues),
        "issues": issues,
    }
