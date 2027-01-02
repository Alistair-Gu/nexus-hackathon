"""Deterministic Lean 4 theorem skeleton synthesizer & header verification (Phase 2)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from draft_ir import (
    ClarificationSession,
    DraftIR,
    DraftParameter,
    DraftTheorem,
    HeaderLock,
    TextSpan,
    TraceLink,
    make_header_hash,
)
from gap_detector import can_synthesize
from lean_runner import ColdLeanBackend, LeanBackend, VerificationResult


class SynthesisBlockedError(RuntimeError):
    """Raised when code synthesis is attempted while blocking gaps remain open."""


def _sanitize_ident(name: str, fallback: str = "theorem_draft") -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_']", "_", name.strip())
    if not cleaned:
        return fallback
    if cleaned[0].isdigit():
        cleaned = f"thm_{cleaned}"
    return cleaned


def _format_goal_expr(thm: DraftTheorem) -> str:
    expr = (thm.goal_expr_lean or thm.goal_expr_raw or "True").strip()
    # Clean trailing punctuation.
    expr = expr.rstrip(".")
    # Replace resolved concept phrases when a Lean identifier was chosen.
    for dref in thm.definitions_referenced:
        if dref.resolved_lean_name and dref.phrase and dref.phrase in expr:
            # Leave standard Lean notations untouched.
            if dref.resolved_lean_name not in ("ExistsBound", "ExistsAbsBound", "NatFun"):
                expr = expr.replace(dref.phrase, dref.resolved_lean_name)
    return expr


def _group_binders(params: list[DraftParameter]) -> list[str]:
    """Group consecutive parameters sharing `(binder_kind, type_expr)` into clean Lean binders."""
    groups: list[tuple[str, str, list[str]]] = []
    for p in params:
        if not p.type_expr:
            raise SynthesisBlockedError(
                f"Parameter `{p.name}` has no resolved type; cannot synthesize Lean header."
            )
        key = (p.binder_kind, p.type_expr.strip())
        if groups and (groups[-1][0], groups[-1][1]) == key:
            groups[-1][2].append(_sanitize_ident(p.name, "x"))
        else:
            groups.append((key[0], key[1], [_sanitize_ident(p.name, "x")]))

    out: list[str] = []
    for kind, ty, names in groups:
        joined = " ".join(names)
        if kind == "implicit":
            out.append(f"{{{joined} : {ty}}}")
        elif kind == "instance":
            out.append(f"[{joined} : {ty}]")
        else:
            out.append(f"({joined} : {ty})")
    return out


def _infer_extra_type_params(thm: DraftTheorem) -> list[str]:
    """Infer `{α : Type}` implicit binders when generic type variables appear in binders/typeclasses."""
    existing_names = {p.name for p in thm.parameters}
    needed: list[str] = []
    text_sources = [p.type_expr or "" for p in thm.parameters] + list(thm.typeclasses)
    for src in text_sources:
        for ch in ("α", "β", "γ", "G", "R", "K"):
            if (
                re.search(rf"(?<![A-Za-z0-9_]){re.escape(ch)}(?![A-Za-z0-9_])", src)
                and ch not in existing_names
                and ch not in needed
            ):
                needed.append(ch)
    return [f"{{{c} : Type}}" for c in needed]


def build_theorem_header(thm: DraftTheorem) -> tuple[str, list[dict[str, str]], str]:
    """Build deterministic Lean 4 header string and structured binder metadata."""
    thm_name = _sanitize_ident(thm.suggested_name, thm.id or "theorem_draft")
    binders_str: list[str] = []
    binders_meta: list[dict[str, str]] = []

    # Implicit generic type parameters first.
    for tp in _infer_extra_type_params(thm):
        binders_str.append(tp)
        inner = tp.strip("{}")
        if ":" in inner:
            n, t = (part.strip() for part in inner.split(":", 1))
            binders_meta.append({"name": n, "type": t, "binder_info": "implicit"})

    # Typeclass instances (e.g., `[AddCommSemigroup α]`).
    for tc in thm.typeclasses:
        tc_clean = tc.strip()
        if not tc_clean:
            continue
        if not tc_clean.startswith("["):
            tc_clean = f"[{tc_clean}]"
        binders_str.append(tc_clean)
        binders_meta.append({"name": "_inst", "type": tc_clean.strip("[]"), "binder_info": "instance"})

    # Value parameters.
    binders_str.extend(_group_binders(thm.parameters))
    for p in thm.parameters:
        binders_meta.append(
            {
                "name": _sanitize_ident(p.name, "x"),
                "type": str(p.type_expr),
                "binder_info": p.binder_kind,
            }
        )

    # Explicit / user-approved hypotheses.
    for idx, hyp in enumerate(thm.hypotheses, start=1):
        if not hyp.lean_expr:
            raise SynthesisBlockedError(
                f"Hypothesis `{hyp.name}` has no resolved Lean proposition."
            )
        h_name = _sanitize_ident(hyp.name or f"h{idx}", f"h{idx}")
        h_expr = hyp.lean_expr.strip()
        binders_str.append(f"({h_name} : {h_expr})")
        binders_meta.append({"name": h_name, "type": h_expr, "binder_info": "explicit"})

    goal_expr = _format_goal_expr(thm)
    binder_block = (" " + " ".join(binders_str)) if binders_str else ""
    header = f"theorem {thm_name}{binder_block} : {goal_expr}"
    return header, binders_meta, goal_expr


def _find_top_level_token(text: str, token: str) -> int:
    pairs = {"(": ")", "{": "}", "[": "]"}
    closers = set(pairs.values())
    stack: list[str] = []
    in_string = False
    escaped = False
    for index, char in enumerate(text):
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char in pairs:
            stack.append(pairs[char])
        elif char in closers:
            if not stack or stack.pop() != char:
                raise ValueError("Replacement header has unbalanced delimiters.")
        elif not stack and text.startswith(token, index):
            if token != ":" or index + 1 == len(text) or text[index + 1] != "=":
                return index
    if stack or in_string:
        raise ValueError("Replacement header has unbalanced delimiters or string literals.")
    return -1


def _find_top_level_colon(text: str) -> int:
    return _find_top_level_token(text, ":")


def _parse_header_binders(binder_block: str) -> list[dict[str, str]]:
    binders: list[dict[str, str]] = []
    pairs = {"(": ")", "{": "}", "[": "]"}
    index = 0
    while index < len(binder_block):
        if binder_block[index].isspace():
            index += 1
            continue
        opener = binder_block[index]
        if opener not in pairs:
            raise ValueError("Replacement header binders must use Lean binder groups.")
        stack = [pairs[opener]]
        in_string = False
        escaped = False
        end = index + 1
        while end < len(binder_block) and stack:
            char = binder_block[end]
            if in_string:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    in_string = False
            elif char == '"':
                in_string = True
            elif char in pairs:
                stack.append(pairs[char])
            elif char in pairs.values():
                if stack.pop() != char:
                    raise ValueError("Replacement header has unbalanced binder delimiters.")
            end += 1
        if stack or in_string:
            raise ValueError("Replacement header has an unclosed binder group.")

        content = binder_block[index + 1:end - 1].strip()
        colon = _find_top_level_colon(content)
        binder_info = {"(": "explicit", "{": "implicit", "[": "instance"}[opener]
        if colon < 0:
            if opener != "[" or not content:
                raise ValueError("Each replacement binder must specify its type.")
            binders.append({"name": "_inst", "type": content, "binder_info": binder_info})
        else:
            names = content[:colon].split()
            type_expr = content[colon + 1:].strip()
            if not names or not type_expr or any(
                re.fullmatch(r"(?:[^\W\d]|_)[\w']*", name, re.UNICODE) is None
                for name in names
            ):
                raise ValueError("Replacement header contains an unsupported binder.")
            binders.extend(
                {"name": name, "type": type_expr, "binder_info": binder_info}
                for name in names
            )
        index = end
    return binders


def parse_replacement_header(header_code: str) -> tuple[str, str, list[dict[str, str]], str]:
    """Validate and normalize one user-approved theorem header."""
    if "--" in header_code or "/-" in header_code:
        raise ValueError("Replacement header cannot contain Lean comments.")
    header = " ".join(header_code.split())
    match = re.match(
        r"^(?:(?:private|protected)\s+)?(?:theorem|lemma)\s+"
        r"([A-Za-z_][A-Za-z0-9_'.]*)\b",
        header,
    )
    if match is None:
        raise ValueError("Replacement must be a single Lean `theorem` or `lemma` header.")
    if re.search(r"\b(?:sorry|admit|axiom)\b", header):
        raise ValueError("Replacement header cannot introduce `sorry`, `admit`, or `axiom`.")

    remainder = header[match.end():]
    colon = _find_top_level_colon(remainder)
    if colon < 0:
        raise ValueError("Replacement header is missing the theorem statement separator `:`.")
    if _find_top_level_token(remainder[colon + 1:], ":=") >= 0:
        raise ValueError("Provide only the theorem header, without a proof body.")
    binders = _parse_header_binders(remainder[:colon].strip())
    goal_expr = remainder[colon + 1:].strip()
    if not goal_expr:
        raise ValueError("Replacement header must include a theorem statement after `:`.")
    return header, match.group(1), binders, goal_expr


def _render_file_preamble(draft: DraftIR, session: ClarificationSession) -> list[str]:
    lines: list[str] = []
    for imp in draft.imports:
        imp_clean = imp.strip()
        if imp_clean:
            lines.append(imp_clean if imp_clean.startswith("import ") else f"import {imp_clean}")
    if draft.imports:
        lines.append("")
    for op in draft.opens:
        op_clean = op.strip()
        if op_clean:
            lines.append(op_clean if op_clean.startswith("open ") else f"open {op_clean}")
    if draft.opens:
        lines.append("")

    if session.approved_axioms:
        lines.append("-- User-approved axioms (disclosed explicitly; NOT derived from Lean):")
        for ax in session.approved_axioms:
            lines.append(f"axiom {ax.name} : {ax.type_expr}")
        lines.append("")

    return lines


def synthesize_skeleton(
    session: ClarificationSession,
    out_path: Path | None = None,
) -> tuple[str, list[TraceLink], dict[str, HeaderLock]]:
    """Render a deterministic Lean 4 skeleton (`sorry` bodies) from a gap-free session."""
    allowed, blocking = can_synthesize(session.gaps)
    if not allowed:
        summary = "; ".join(f"{g.id} ({g.category}): {g.question}" for g in blocking)
        raise SynthesisBlockedError(
            f"Cannot synthesize Lean skeleton while {len(blocking)} blocking gap(s) remain open: {summary}"
        )

    session.state = "HEADER_SYNTHESIS"
    lines = _render_file_preamble(session.draft_ir, session)
    trace_map: list[TraceLink] = []
    header_locks: dict[str, HeaderLock] = {}

    for t_idx, thm in enumerate(session.draft_ir.theorems):
        if t_idx > 0:
            lines.append("")
        override = session.header_overrides.get(thm.id)
        if override:
            header, thm_name, binders_meta, goal_expr = parse_replacement_header(override)
        else:
            header, binders_meta, goal_expr = build_theorem_header(thm)
            thm_name = _sanitize_ident(thm.suggested_name, thm.id or "theorem_draft")
        start_line = len(lines) + 1
        lines.append(f"{header} := by")
        lines.append(f"  -- [SKELETON PLACEHOLDER — theorem body not yet synthesized]")
        lines.append(f"  sorry")
        end_line = len(lines)

        header_locks[thm.id] = HeaderLock(
            theorem_id=thm.id,
            name=thm_name,
            binders=binders_meta,
            elaborated_type=goal_expr,
            conclusion=goal_expr,
            header_code=header,
            sha256=make_header_hash(thm_name, binders_meta, goal_expr),
        )
        trace_map.append(
            TraceLink(
                human_ref=thm.id,
                human_span=thm.span,
                lean_ref=f"{thm.id}.header",
                lean_span=TextSpan(start_line, 0, start_line, len(header)),
            )
        )
        # Preserve step anchors as comments if helpful for Phase 3.
        if thm.steps:
            trace_map.append(
                TraceLink(
                    human_ref=f"{thm.id}.steps",
                    human_span=thm.steps[0].span,
                    lean_ref=f"{thm.id}.body",
                    lean_span=TextSpan(start_line + 1, 2, end_line, 7),
                )
            )

    code = "\n".join(lines).rstrip() + "\n"
    session.skeleton_code = code
    session.trace_map = trace_map
    session.header_locks = header_locks
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(code, encoding="utf-8")
        session.skeleton_path = str(out_path)
    return code, trace_map, header_locks


def verify_skeleton(
    session: ClarificationSession,
    backend: LeanBackend | None = None,
    project_dir: Path | None = None,
    filename: str = "Skeleton.lean",
) -> VerificationResult:
    """Verify the synthesized skeleton header using Lean 4 (warnings for `sorry` are expected)."""
    if not session.skeleton_code:
        raise ValueError("No skeleton_code present in session; run synthesize_skeleton() first.")

    session.state = "HEADER_VERIFICATION"
    runner = backend or ColdLeanBackend()
    result = runner.verify_code(
        session.skeleton_code,
        filename=filename,
        project_dir=project_dir,
    )
    session.last_verification = {
        "stage": "header",
        "success": result.success,
        "has_errors": result.has_errors,
        "has_sorry": result.has_sorry,
        "backend": result.backend_name,
        "elapsed_s": result.elapsed_s,
        "diagnostics": [
            {
                "severity": d.severity,
                "line": d.line,
                "col": d.col,
                "message": d.message,
            }
            for d in result.diagnostics
        ],
    }
    if result.success:
        session.state = "HEADER_VERIFIED"
    else:
        session.state = "AWAITING_USER_CLARIFICATION"
    return result
