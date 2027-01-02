"""Phase 3 bounded repair loop with Header-Lock & No-Unapproved-`sorry`/Axiom invariants."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from clarification_engine import escalate_semantic_error
from draft_ir import ClarificationSession, HeaderLock
from error_triage import TriageSummary, triage_diagnostics
from lean_runner import LeanBackend, VerificationResult, _strip_lean_comments
from llm_client import choose_backend
from proof_synthesizer import assemble_proof_file, synthesize_theorem_body


SORRY_TOKEN_RE = re.compile(r"\b(sorry|admit)\b")
AXIOM_DECL_RE = re.compile(
    r"^\s*(?:@\[[^\]]*\]\s*)*(?:(?:private|protected|noncomputable|local|unsafe)\s+)*axiom\s+([a-zA-Z_][a-zA-Z0-9_']*)\b",
    re.MULTILINE,
)


def _top_level_header_followed_by_assign(code: str, header: str) -> bool:
    """True when `header` occurs outside nested delimiters and is followed by `:=`."""
    pairs = {"(": ")", "{": "}", "[": "]"}
    closers = set(pairs.values())
    stack: list[str] = []
    in_string = False
    escaped = False
    index = 0
    while index < len(code):
        char = code[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            index += 1
            continue
        if char == "-" and index + 1 < len(code) and code[index + 1] == "-":
            newline = code.find("\n", index)
            index = len(code) if newline < 0 else newline + 1
            continue
        if char == "/" and index + 1 < len(code) and code[index + 1] == "-":
            close = code.find("-/", index + 2)
            index = len(code) if close < 0 else close + 2
            continue
        if char == '"':
            in_string = True
            index += 1
            continue
        if char in pairs:
            stack.append(pairs[char])
            index += 1
            continue
        if char in closers:
            if stack and stack[-1] == char:
                stack.pop()
            index += 1
            continue
        if not stack and code.startswith(header, index):
            tail = code[index + len(header):].lstrip()
            if tail.startswith(":="):
                return True
        index += 1
    return False


def check_header_lock_invariant(
    code: str,
    header_locks: dict[str, HeaderLock],
) -> list[str]:
    """Require each locked header to introduce its declaration, not merely appear as text.

    A substring match lets a candidate keep the original header and wrap it with
    extra binders. The locked text must occur outside nested delimiters and be
    followed by `:=`.
    """
    violations: list[str] = []
    normalized_code = " ".join(code.split())
    for thm_id, lock in header_locks.items():
        expected = " ".join(lock.header_code.split())
        if not expected or not _top_level_header_followed_by_assign(normalized_code, expected):
            violations.append(
                f"Header-lock violation for `{thm_id}` ({lock.name}): "
                f"expected `{lock.header_code}` to appear verbatim before `:=`."
            )
    return violations


def check_no_unapproved_placeholders(
    bodies_by_thm_id: dict[str, str],
    code: str,
    session: ClarificationSession,
) -> list[str]:
    """Block any `sorry`, `admit`, or `axiom` that was NOT explicitly approved by the user."""
    violations: list[str] = []

    approved_sorry_count = len(session.approved_sorry_steps)
    total_body_sorry = sum(
        len(SORRY_TOKEN_RE.findall(_strip_lean_comments(body)))
        for body in bodies_by_thm_id.values()
    )
    if total_body_sorry > approved_sorry_count:
        violations.append(
            f"Unapproved `sorry`/`admit` detected: found {total_body_sorry} placeholder(s), "
            f"but user only approved {approved_sorry_count} step(s)."
        )

    approved_axiom_names = {a.name for a in session.approved_axioms}
    found_axioms = set(AXIOM_DECL_RE.findall(_strip_lean_comments(code)))
    unapproved_axioms = sorted(found_axioms - approved_axiom_names)
    if unapproved_axioms:
        violations.append(
            f"Unapproved `axiom` declaration(s) detected: {', '.join(unapproved_axioms)}."
        )
    return violations


def _apply_deterministic_mechanical_fix(
    body: str,
    triage: TriageSummary,
) -> str | None:
    """Apply safe, deterministic body-only repairs before invoking an LLM."""
    updated = body
    changed = False
    for item in triage.items:
        if item.reason_code == "missing_namespace_open" and item.candidates:
            best = item.candidates[0].get("name", "")
            m = re.search(r"unknown (?:identifier|constant)\s+'([^']+)'", item.diagnostic.message)
            if m and best:
                old_ident = m.group(1)
                new_updated = re.sub(rf"\b{re.escape(old_ident)}\b", best, updated)
                if new_updated != updated:
                    updated = new_updated
                    changed = True
        elif item.reason_code == "simp_no_progress":
            new_updated = re.sub(r"\bsimp(?:\s+only)?(?:\s*\[[^\]]*\])?", "rfl", updated, count=1)
            if new_updated != updated:
                updated = new_updated
                changed = True
    return updated if changed else None


def run_synthesis_and_repair(
    session: ClarificationSession,
    lean_backend: LeanBackend,
    env_resolver: Any | None = None,
    llm_backend: str = "auto",
    model: str | None = None,
    project_dir: Path | None = None,
    out_path: Path | None = None,
    max_mechanical_retries: int | None = None,
    max_lean_retries: int = 3,
    max_model_retries: int = 1,
    skip_verify: bool = False,
) -> dict[str, Any]:
    """Synthesize proof bodies, enforce anti-cheat invariants, and run bounded repair."""
    if max_mechanical_retries is not None:
        max_lean_retries = max_mechanical_retries
    if not session.draft_ir.theorems:
        session.state = "FAILED"
        session.error_message = "DraftIR contains no theorems."
        return {"completed": False, "reason": session.error_message}

    session.state = "BODY_SYNTHESIS"
    bodies: dict[str, str] = {}
    for thm in session.draft_ir.theorems:
        bodies[thm.id] = synthesize_theorem_body(
            thm,
            session,
            env_resolver=env_resolver,
            llm_backend=llm_backend,
            model=model,
        )

    retries_left = max_lean_retries
    lean_attempts = 0
    model_retries_used = 0
    last_failure_signature: tuple[str, ...] | None = None
    filename = out_path.name if out_path is not None else f"{session.session_id}.proof.lean"

    while True:
        code, header_ranges = assemble_proof_file(session, bodies, out_path=out_path)

        # Anti-cheat invariants BEFORE even accepting verification output.
        header_guardrail_errors = check_header_lock_invariant(code, session.header_locks)
        placeholder_guardrail_errors = check_no_unapproved_placeholders(bodies, code, session)
        guardrail_errors = header_guardrail_errors + placeholder_guardrail_errors
        if guardrail_errors:
            msg = "\n".join(guardrail_errors)
            if header_guardrail_errors and not placeholder_guardrail_errors:
                escalate_semantic_error(
                    session,
                    msg,
                    target_ref=session.draft_ir.theorems[0].id,
                    category="header_change_request",
                )
            else:
                session.state = "FAILED"
                session.error_message = msg
            session.repair_attempts.append(
                {"attempt": lean_attempts, "status": "guardrail_violation", "errors": guardrail_errors}
            )
            return {"completed": False, "reason": "guardrail_violation", "errors": guardrail_errors}

        if skip_verify:
            session.state = "COMPLETE"
            return {"completed": True, "skipped_verify": True, "code": code}

        session.state = "BODY_VERIFICATION"
        lean_attempts += 1
        ver: VerificationResult = lean_backend.verify_code(
            code,
            filename=filename,
            project_dir=project_dir,
        )
        session.last_verification = {
            "stage": "body",
            "success": ver.success,
            "has_errors": ver.has_errors,
            "has_sorry": ver.has_sorry,
            "backend": ver.backend_name,
            "elapsed_s": ver.elapsed_s,
            "diagnostics": [
                {"severity": d.severity, "line": d.line, "col": d.col, "message": d.message}
                for d in ver.diagnostics
            ],
        }

        if ver.success:
            # Final audit: if Lean reports sorryAx / 'declaration uses sorry' without user approval, reject.
            if ver.has_sorry and not session.approved_sorry_steps:
                msg = "Lean reported `sorry` usage, but no steps were approved as `sorry` by the user."
                escalate_semantic_error(session, msg, category="unjustified_step")
                return {"completed": False, "reason": "unapproved_sorry", "errors": [msg]}
            session.state = "COMPLETE"
            return {"completed": True, "has_sorry": ver.has_sorry, "code": code}

        failure_signature = tuple(
            sorted(f"{d.line}:{d.col}:{d.message}" for d in ver.diagnostics)
        )
        if failure_signature and failure_signature == last_failure_signature:
            session.repair_attempts.append(
                {
                    "attempt": lean_attempts,
                    "status": "identical_failure_stopped",
                    "diagnostics": list(failure_signature),
                }
            )
            return {
                "completed": False,
                "reason": "identical_failure",
                "diagnostics": list(failure_signature),
            }
        last_failure_signature = failure_signature

        if lean_attempts >= max_lean_retries:
            session.repair_attempts.append(
                {"attempt": lean_attempts, "status": "lean_budget_exhausted"}
            )
            return {
                "completed": False,
                "reason": "lean_retry_limit",
                "diagnostics": [
                    {"severity": d.severity, "line": d.line, "col": d.col, "message": d.message}
                    for d in ver.diagnostics
                ],
            }

        sorted_ranges = sorted(header_ranges.values(), key=lambda r: r[0])
        if len(sorted_ranges) <= 1:
            header_end = sorted_ranges[0][1] if sorted_ranges else 0
            triage = triage_diagnostics(
                ver.diagnostics,
                header_end_line=header_end,
                env_resolver=env_resolver,
                retries_remaining=retries_left,
            )
        else:
            # Map each diagnostic to its owning theorem's header_end_line so body errors
            # in earlier theorems are not misclassified as header violations.
            combined_items = []
            for diag in ver.diagnostics:
                owner_end = 0
                for h_start, h_end in sorted_ranges:
                    if diag.line >= h_start:
                        owner_end = h_end
                    else:
                        break
                # Only treat a diagnostic as inside a locked header when it falls
                # within that theorem's header span (not its proof body).
                in_header = any(h_start <= diag.line <= h_end for h_start, h_end in sorted_ranges)
                diag_header_end = owner_end if in_header else 0
                per_diag = triage_diagnostics(
                    [diag],
                    header_end_line=diag_header_end,
                    env_resolver=env_resolver,
                    retries_remaining=retries_left,
                )
                combined_items.extend(per_diag.items)
            has_semantic = any(i.classification == "semantic_error" for i in combined_items)
            has_guardrail = any(i.classification == "guardrail_violation" for i in combined_items)
            can_repair = bool(combined_items) and not has_semantic and not has_guardrail
            triage = TriageSummary(
                items=combined_items,
                has_semantic_errors=has_semantic,
                has_guardrail_violations=has_guardrail,
                can_auto_repair=can_repair,
            )

        if not triage.can_auto_repair:
            for item in triage.items:
                if item.classification in ("semantic_error", "guardrail_violation"):
                    options = []
                    if item.candidates:
                        options = [
                            {
                                "id": f"cand_{i}",
                                "label": f"`{c.get('name')}` — {c.get('signature', '')[:80]}",
                                "patch": {"lean_name": c.get("name"), "import": c.get("module")},
                            }
                            for i, c in enumerate(item.candidates[:5], start=1)
                        ]
                    elif item.escalation_category == "unjustified_step":
                        tid = session.draft_ir.theorems[0].id
                        options = [
                            {"id": "supply_lemma", "label": "Supply a lemma or proof hint", "patch": {"resolution_kind": "supply_lemma"}},
                            {"id": "mark_sorry", "label": "Allow explicit `sorry` placeholder", "patch": {"resolution_kind": "allow_sorry", "target_step_id": f"{tid}.s1"}},
                            {"id": "add_axiom", "label": "Add explicit user-approved `axiom`", "patch": {"resolution_kind": "add_axiom", "target_step_id": f"{tid}.s1"}},
                        ]
                    escalate_semantic_error(
                        session,
                        item.escalation_question or item.diagnostic.message,
                        target_ref=session.draft_ir.theorems[0].id,
                        category=item.escalation_category or "semantic_verification_error",
                        options=options,
                    )
            session.repair_attempts.append(
                {
                    "attempt": lean_attempts,
                    "status": "escalated",
                    "items": [
                        {"classification": i.classification, "reason_code": i.reason_code, "message": i.diagnostic.message}
                        for i in triage.items
                    ],
                }
            )
            return {"completed": False, "reason": "semantic_escalation", "triage": len(triage.items)}

        # Mechanical repair step (bounded).
        session.state = "AUTO_REPAIRING"
        retries_left -= 1
        feedback = "\n".join(
            f"- [{i.reason_code}] line {i.diagnostic.line}: {i.diagnostic.message} ({i.suggested_action})"
            for i in triage.items
        )
        session.repair_attempts.append(
            {
                "attempt": lean_attempts,
                "status": "mechanical_retry",
                "feedback": feedback,
            }
        )

        # First try deterministic body fixes; otherwise ask LLM to repair body only.
        any_det_change = False
        for thm in session.draft_ir.theorems:
            det_fixed = _apply_deterministic_mechanical_fix(bodies[thm.id], triage)
            if det_fixed is not None:
                bodies[thm.id] = det_fixed
                any_det_change = True

        if not any_det_change:
            if choose_backend(llm_backend) == "none":
                # Cannot synthesize further mechanical repairs offline; escalate cleanly.
                escalate_semantic_error(
                    session,
                    f"Offline mechanical repair cannot resolve:\n{feedback}",
                    category="unjustified_step",
                )
                return {"completed": False, "reason": "offline_repair_stopped"}
            if model_retries_used >= max_model_retries:
                return {"completed": False, "reason": "model_retry_limit"}
            model_retries_used += 1
            for thm in session.draft_ir.theorems:
                bodies[thm.id] = synthesize_theorem_body(
                    thm,
                    session,
                    env_resolver=env_resolver,
                    llm_backend=llm_backend,
                    model=model,
                    repair_feedback=feedback,
                )
