"""Phase 3 tactic-level proof body synthesizer (respects header lock & approved `sorry`/axioms)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from draft_ir import ClarificationSession, DraftStep, DraftTheorem
from llm_client import LLMNotConfiguredError, call_llm_json, choose_backend
from skeleton_synthesizer import _render_file_preamble, build_theorem_header


def _gather_relevant_lemmas(
    thm: DraftTheorem,
    env_resolver: Any | None,
    limit: int = 12,
) -> list[dict[str, Any]]:
    if env_resolver is None:
        return []
    if hasattr(env_resolver, "count") and env_resolver.count() == 0:
        return []
    queries: list[str] = [thm.goal_expr_lean or thm.goal_expr_raw]
    for d in thm.definitions_referenced:
        queries.append(d.resolved_lean_name or d.phrase)
    for s in thm.steps:
        queries.extend(s.cited_lemmas)
        if s.user_hint:
            queries.append(s.user_hint)

    seen: set[str] = set()
    collected: list[dict[str, Any]] = []
    for q in queries:
        if not q.strip():
            continue
        for hit in env_resolver.search(q, limit=5):
            if hit["name"] not in seen:
                seen.add(hit["name"])
                collected.append(hit)
                if len(collected) >= limit:
                    return collected
    return collected


def _normalize_body_lines(body: str) -> list[str]:
    """Ensure body lines are cleanly indented by 2 spaces under `:= by`."""
    cleaned = body.strip()
    # Strip markdown code fences if an LLM returned them.
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    # Strip leading `by` if duplicated.
    if cleaned.startswith("by\n"):
        cleaned = cleaned[3:]
    elif cleaned.startswith("by "):
        cleaned = cleaned[3:]
    elif cleaned.startswith(":= by"):
        cleaned = cleaned[5:].lstrip()

    raw_lines = [ln.rstrip() for ln in cleaned.splitlines() if ln.strip()]
    if not raw_lines:
        return ["  sorry"]

    # Preserve relative indentation while normalizing minimum indent to 2 spaces.
    indents = [len(ln) - len(ln.lstrip(" ")) for ln in raw_lines]
    min_indent = min(indents) if indents else 0
    return ["  " + ln[min_indent:] for ln in raw_lines]


def _synthesize_body_offline(
    thm: DraftTheorem,
    session: ClarificationSession,
) -> str:
    """Deterministic tactic-body scaffold when no LLM backend is configured."""
    lines: list[str] = []
    approved_sorry = set(session.approved_sorry_steps)

    if thm.steps:
        for s in thm.steps:
            if s.id in approved_sorry or s.justification_status == "user_sorry":
                lines.append(f"-- [USER-APPROVED SORRY: {s.id}] {s.human_text}")
                lines.append("sorry")
                continue
            if s.justification_status == "user_axiom":
                lines.append(f"-- [USER-APPROVED AXIOM: {s.id}] {s.human_text}")
                lines.append("exact by trivial")
                continue
            low = s.human_text.lower()
            if s.user_hint:
                lines.append(f"-- Hint from user ({s.id}): {s.user_hint}")
            if "induction" in low and thm.parameters:
                lines.append(f"induction {thm.parameters[0].name} <;> simp [*]")
            elif s.cited_lemmas:
                lemma_list = ", ".join(s.cited_lemmas)
                lines.append(f"simp [{lemma_list}]")
            else:
                lines.append(f"-- Step {s.id}: {s.human_text}")
                lines.append("simp")
    else:
        goal = (thm.goal_expr_lean or thm.goal_expr_raw).strip()
        if thm.parameters and re.search(r"\+\s*0|=\s*.*-\s*0", goal):
            p = thm.parameters[0].name
            lines.append(f"induction {p} with")
            lines.append("| zero => rfl")
            lines.append("| succ k ih => simp [ih]")
        else:
            lines.append("rfl")

    return "\n".join(lines)


def _validate_body_payload(payload: dict[str, Any]) -> str | None:
    if not isinstance(payload.get("tactic_body"), str) or not payload["tactic_body"].strip():
        return "`tactic_body` must be a non-empty string containing Lean 4 tactics."
    return None


def synthesize_theorem_body(
    thm: DraftTheorem,
    session: ClarificationSession,
    env_resolver: Any | None = None,
    llm_backend: str = "auto",
    model: str | None = None,
    repair_feedback: str | None = None,
) -> str:
    """Synthesize only the tactic proof body (NEVER modifies the theorem header)."""
    chosen = choose_backend(llm_backend)
    if chosen == "none":
        return _synthesize_body_offline(thm, session)

    lock = session.header_locks.get(thm.id)
    header_code = lock.header_code if lock else build_theorem_header(thm)[0]
    lemmas = _gather_relevant_lemmas(thm, env_resolver)
    approved_sorry = sorted(set(session.approved_sorry_steps))
    approved_axioms = [a.name for a in session.approved_axioms]

    use_have_scaffolding = len(thm.steps) >= 5
    strategy_note = (
        "Use `have` sub-claims corresponding to each human step to keep the proof modular and traceable."
        if use_have_scaffolding
        else "Keep the tactic proof direct and concise."
    )

    system_prompt = (
        "You are a Lean 4 tactic proof synthesizer.\n"
        "STRICT RULES:\n"
        "1. Emit ONLY the tactic body that goes AFTER `:= by`. Do NOT emit or alter the theorem header, binders, or imports.\n"
        "2. Do NOT emit `sorry`, `admit`, or `axiom` unless the step ID is explicitly listed in `approved_sorry_steps`.\n"
        "3. Prefer lemmas listed in `candidate_lemmas` rather than inventing names.\n"
        f"4. {strategy_note}\n"
        '5. Return ONLY JSON: {"tactic_body": "...", "used_lemmas": ["..."]}\n'
    )

    step_payload = [
        {
            "id": s.id,
            "human_text": s.human_text,
            "justification_status": s.justification_status,
            "cited_lemmas": s.cited_lemmas,
            "user_hint": s.user_hint,
        }
        for s in thm.steps
    ]
    user_lines = [
        f"Locked theorem header:\n{header_code} := by",
        "",
        f"Human proof steps:\n{step_payload}",
        "",
        f"Approved `sorry` steps: {approved_sorry}",
        f"Approved custom axioms: {approved_axioms}",
        "",
        "Candidate Mathlib/local lemmas:",
        "\n".join(f"- {l['name']} : {l['signature']}" for l in lemmas) or "(none indexed)",
    ]
    if repair_feedback:
        user_lines.extend(["", "Repair feedback (fix mechanical issues ONLY — do NOT alter header):", repair_feedback])

    try:
        resp = call_llm_json(
            system_prompt,
            "\n".join(user_lines),
            backend=chosen,
            model=model,
            schema_validator=_validate_body_payload,
            max_retries=1,
        )
        return str(resp["tactic_body"])
    except LLMNotConfiguredError:
        return _synthesize_body_offline(thm, session)


def assemble_proof_file(
    session: ClarificationSession,
    bodies_by_thm_id: dict[str, str],
    out_path: Path | None = None,
) -> tuple[str, dict[str, tuple[int, int]]]:
    """Assemble full `.lean` file using locked headers and synthesized bodies.

    Returns `(full_code, header_line_ranges)` where `header_line_ranges[thm_id]`
    is `(start_line, end_line)` (1-indexed) for guardrail checks.
    """
    lines = _render_file_preamble(session.draft_ir, session)
    header_ranges: dict[str, tuple[int, int]] = {}

    for t_idx, thm in enumerate(session.draft_ir.theorems):
        if t_idx > 0:
            lines.append("")
        lock = session.header_locks.get(thm.id)
        header = lock.header_code if lock else build_theorem_header(thm)[0]
        h_start = len(lines) + 1
        lines.append(f"{header} := by")
        h_end = len(lines)
        header_ranges[thm.id] = (h_start, h_end)

        body = bodies_by_thm_id.get(thm.id, "sorry")
        lines.extend(_normalize_body_lines(body))

    code = "\n".join(lines).rstrip() + "\n"
    session.proof_code = code
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(code, encoding="utf-8")
        session.proof_path = str(out_path)
    return code, header_ranges
