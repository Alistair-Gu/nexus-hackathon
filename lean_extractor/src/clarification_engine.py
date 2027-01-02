"""Clarification Engine: state machine, answer validation, patch application, re-check loop."""

from __future__ import annotations

import re
from typing import Any

from draft_ir import (
    ApprovedAxiom,
    ClarificationSession,
    DraftHypothesis,
    DraftIR,
    DraftStep,
    DraftTheorem,
    Gap,
    GapResolution,
    utc_now_iso,
)
from gap_detector import can_synthesize, detect_gaps


def _find_theorem(draft: DraftIR, target_ref: str) -> DraftTheorem | None:
    for thm in draft.theorems:
        if target_ref.startswith(thm.id):
            return thm
    return draft.theorems[0] if draft.theorems else None


def _find_step(steps: list[DraftStep], step_id: str) -> DraftStep | None:
    for s in steps:
        if s.id == step_id:
            return s
        child = _find_step(s.children, step_id)
        if child is not None:
            return child
    return None


def _add_unique(lst: list[str], item: str | None) -> None:
    if item and item not in lst:
        lst.append(item)


def _apply_patch(
    session: ClarificationSession,
    gap: Gap,
    patch: dict[str, Any],
    resolution: GapResolution,
) -> None:
    thm = _find_theorem(session.draft_ir, gap.target_ref)
    if thm is None:
        return

    # Imports / typeclasses.
    if patch.get("import"):
        _add_unique(session.draft_ir.imports, str(patch["import"]))
    if patch.get("typeclass"):
        _add_unique(thm.typeclasses, str(patch["typeclass"]))

    # Missing type patches (supports both existing untyped params and newly flagged unbound vars).
    if gap.category == "missing_type" and patch.get("type_expr"):
        ty = str(patch["type_expr"])
        pid_list: list[str] = []
        unbound_list: list[str] = []
        if "params:" in gap.target_ref:
            seg = gap.target_ref.split("params:", 1)[1].split(";", 1)[0]
            pid_list = [x for x in seg.split(",") if x]
        if "unbound:" in gap.target_ref:
            seg = gap.target_ref.split("unbound:", 1)[1].split(";", 1)[0]
            unbound_list = [x for x in seg.split(",") if x]
        for param in thm.parameters:
            if param.id in pid_list or not param.type_expr:
                param.type_expr = ty
                param.type_source = "user_resolved"
        existing_names = {p.name for p in thm.parameters}
        for uname in unbound_list:
            if uname not in existing_names:
                from draft_ir import DraftParameter

                thm.parameters.append(
                    DraftParameter(
                        id=f"param_{len(thm.parameters) + 1}",
                        name=uname,
                        role="variable",
                        binder_kind="explicit",
                        type_expr=ty,
                        type_source="user_resolved",
                    )
                )
                existing_names.add(uname)

    # Override all Nat types (e.g., user chose to switch Nat -> Int for subtraction).
    if patch.get("override_type"):
        new_ty = str(patch["override_type"])
        for param in thm.parameters:
            if param.type_expr in ("Nat", "ℕ"):
                param.type_expr = new_ty
                param.type_source = "user_resolved"

    if patch.get("replace_hypothesis"):
        hypothesis_id = str(patch["replace_hypothesis"])
        hyp = next((item for item in thm.hypotheses if item.id == hypothesis_id), None)
        if hyp is not None:
            hyp.lean_expr = str(patch.get("lean_expr") or resolution.value or "")
            hyp.source = "user_resolved"

    if patch.get("goal_expr_lean"):
        thm.goal_expr_lean = str(patch["goal_expr_lean"])

    # Implicit hypothesis addition.
    if patch.get("add_hypothesis"):
        hyp_expr = str(patch["add_hypothesis"])
        hyp_name = str(patch.get("hypothesis_name") or f"h{len(thm.hypotheses) + 1}")
        thm.hypotheses.append(
            DraftHypothesis(
                id=f"h_{len(thm.hypotheses) + 1}",
                name=hyp_name,
                raw_text=hyp_expr,
                lean_expr=hyp_expr,
                source="user_resolved",
            )
        )

    # Explicit user acceptance of totalized operations is tracked via the
    # preserved resolved Gap record (matched by `dedup_key`) so we never re-ask.

    # Ambiguous definition / Mathlib resolution.
    ref_id = patch.get("target_ref_id")
    if ref_id and patch.get("lean_name"):
        for dref in thm.definitions_referenced:
            if dref.id == ref_id:
                dref.resolved_lean_name = str(patch["lean_name"])
                dref.status = "resolved"
                break

    # Step-level justifications (unjustified_step).
    target_step_id = patch.get("target_step_id") or resolution.target_step_id or gap.target_ref
    step = _find_step(thm.steps, target_step_id)
    if step is not None:
        if resolution.kind == "allow_sorry":
            step.justification_status = "user_sorry"
            _add_unique(session.approved_sorry_steps, step.id)
        elif resolution.kind == "add_axiom":
            step.justification_status = "user_axiom"
            ax_name = resolution.axiom_name or f"user_axiom_{step.id.replace('.', '_')}"
            ax_type = resolution.axiom_type or "Prop"
            session.approved_axioms.append(
                ApprovedAxiom(name=ax_name, type_expr=ax_type, source_gap_id=gap.id)
            )
        elif resolution.kind == "supply_lemma":
            step.justification_status = "justified"
            lemma_txt = resolution.lemma_text or str(resolution.value or "")
            step.user_hint = lemma_txt
            if lemma_txt:
                step.cited_lemmas.append(lemma_txt)


def refresh_gaps(
    session: ClarificationSession,
    env_resolver: Any | None = None,
    include_body_gaps: bool = True,
) -> ClarificationSession:
    """Re-run deterministic gap detection and update the session state machine."""
    session.state = "GAP_DETECTION"
    session.gaps = detect_gaps(
        session.draft_ir,
        existing_gaps=session.gaps,
        env_resolver=env_resolver,
        include_body_gaps=include_body_gaps,
    )
    allowed, _ = can_synthesize(session.gaps)
    session.state = "HEADER_SYNTHESIS" if allowed else "AWAITING_USER_CLARIFICATION"
    session.updated_at = utc_now_iso()
    return session


def apply_answer(
    session: ClarificationSession,
    gap_id: str,
    answer: str | dict[str, Any],
    env_resolver: Any | None = None,
    include_body_gaps: bool = True,
) -> ClarificationSession:
    """Resolve a single gap using an option ID, free text, or structured resolution dict.

    Re-runs `gap_detector.detect_gaps` immediately afterwards so secondary gaps
    introduced by the user's choice are surfaced before synthesis proceeds.
    """
    gap = next((g for g in session.gaps if g.id == gap_id), None)
    if gap is None:
        raise KeyError(f"Unknown gap ID: {gap_id!r}")
    replacement_header: str | None = None
    if gap.category == "header_change_request":
        if not isinstance(answer, dict) or answer.get("kind") != "replace_header":
            raise ValueError(
                "This header gap requires {kind: 'replace_header', header_code: '...'}."
            )
        header_code = str(answer.get("header_code", "")).strip()
        if not header_code:
            raise ValueError("Replacement header must not be empty.")
        from skeleton_synthesizer import parse_replacement_header

        replacement_header = parse_replacement_header(header_code)[0]
        thm = _find_theorem(session.draft_ir, gap.target_ref)
        if thm is None:
            raise ValueError("Could not identify the theorem for this header replacement.")
        session.header_overrides[thm.id] = replacement_header

    patch: dict[str, Any] = {}
    if isinstance(answer, dict):
        kind = str(answer.get("kind", "free_text"))
        opt_id = answer.get("option_id")
        if kind == "option" and opt_id:
            opt = next((o for o in gap.options if o.id == opt_id), None)
            if opt is None:
                raise ValueError(f"Unknown option_id {opt_id!r} for gap {gap_id!r}")
            patch = dict(opt.patch)
            kind = str(patch.get("resolution_kind", "option"))
        resolution = GapResolution(
            kind=kind,
            value=replacement_header if replacement_header is not None else answer.get("value"),
            option_id=opt_id,
            target_step_id=answer.get("target_step_id") or patch.get("target_step_id"),
            axiom_name=answer.get("axiom_name"),
            axiom_type=answer.get("axiom_type"),
            lemma_text=answer.get("lemma_text") or (
                str(answer.get("value")) if kind == "supply_lemma" and answer.get("value") else None
            ),
        )
        if not patch and gap.category == "missing_type" and resolution.value:
            patch = {"type_expr": str(resolution.value)}
        if not patch and gap.category == "implicit_hypothesis" and resolution.value:
            if ".hypothesis:" in gap.target_ref:
                patch = {
                    "replace_hypothesis": gap.target_ref.rsplit(":", 1)[1],
                    "lean_expr": str(resolution.value),
                }
            else:
                patch = {"add_hypothesis": str(resolution.value)}
        if not patch and gap.category == "goal_translation" and resolution.value:
            patch = {"goal_expr_lean": str(resolution.value)}
    else:
        raw_str = answer.strip()
        if not raw_str:
            raise ValueError(f"Answer for gap {gap_id!r} must not be empty.")
        # Match option by ID or 1-based index.
        opt = next((o for o in gap.options if o.id == raw_str), None)
        if opt is None and raw_str.isdigit():
            idx = int(raw_str) - 1
            if 0 <= idx < len(gap.options):
                opt = gap.options[idx]

        if opt is not None:
            patch = dict(opt.patch)
            kind = str(patch.get("resolution_kind", "option"))
            resolution = GapResolution(
                kind=kind,
                value=opt.label,
                option_id=opt.id,
                target_step_id=patch.get("target_step_id"),
            )
        elif gap.allow_free_text:
            resolution = GapResolution(kind="free_text", value=raw_str)
            if gap.category == "missing_type":
                patch = {"type_expr": raw_str}
            elif gap.category == "implicit_hypothesis":
                if ".hypothesis:" in gap.target_ref:
                    patch = {
                        "replace_hypothesis": gap.target_ref.rsplit(":", 1)[1],
                        "lean_expr": raw_str,
                    }
                else:
                    patch = {"add_hypothesis": raw_str}
            elif gap.category == "goal_translation":
                patch = {"goal_expr_lean": raw_str}
            elif gap.category == "unjustified_step":
                resolution.kind = "supply_lemma"
                resolution.lemma_text = raw_str
                patch = {"target_step_id": gap.target_ref, "resolution_kind": "supply_lemma"}
            elif gap.category in ("ambiguous_definition", "multiple_mathlib_matches"):
                patch = {"lean_name": raw_str, "target_ref_id": gap.target_ref.split(".")[-1]}
        else:
            raise ValueError(f"Gap {gap_id!r} requires selecting one of its options.")

    gap.resolution = resolution
    gap.status = "resolved"
    _apply_patch(session, gap, patch, resolution)

    session.resolution_history.append(
        {
            "gap_id": gap.id,
            "category": gap.category,
            "question": gap.question,
            "answer": answer,
            "resolved_kind": resolution.kind,
            "resolved_at": resolution.resolved_at,
        }
    )

    return refresh_gaps(session, env_resolver=env_resolver, include_body_gaps=include_body_gaps)


def escalate_semantic_error(
    session: ClarificationSession,
    message: str,
    target_ref: str = "draft_thm_1",
    category: str = "semantic_verification_error",
    options: list[dict[str, Any]] | None = None,
) -> Gap:
    """Append a new blocking clarification gap escalated from Lean verification."""
    from draft_ir import GapOption

    nums = [
        int(m.group(1))
        for g in session.gaps
        if (m := re.match(r"gap_(\d+)$", g.id))
    ]
    next_id = f"gap_{(max(nums) if nums else 0) + 1}"
    gap = Gap(
        id=next_id,
        category=category,
        severity="blocking",
        status="open",
        origin="verification",
        target_ref=target_ref,
        trigger_text=message[:200],
        question=message,
        options=[
            GapOption(id=o["id"], label=o["label"], patch=dict(o.get("patch", {})))
            for o in (options or [])
        ],
        allow_free_text=category != "header_change_request",
    )
    session.gaps.append(gap)
    session.state = "AWAITING_USER_CLARIFICATION"
    session.updated_at = utc_now_iso()
    return gap


def format_gap_prompt(gap: Gap) -> str:
    """Render a concise CLI-friendly prompt for a single Gap."""
    lines = [
        f"[{gap.id}] ({gap.category}) {gap.question}",
        f"  Trigger: {gap.trigger_text}",
    ]
    for idx, opt in enumerate(gap.options, start=1):
        lines.append(f"  {idx}. {opt.label}  [id: {opt.id}]")
    if gap.allow_free_text:
        lines.append("  (Or enter custom text)")
    return "\n".join(lines)
