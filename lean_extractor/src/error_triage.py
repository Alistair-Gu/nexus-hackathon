"""Deterministic error triage separating mechanical syntax fixes from semantic questions."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from lean_runner import LeanDiagnostic


MECHANICAL_SYNTAX_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("unexpected_token", re.compile(r"unexpected token|expected ['\"]|expected token", re.IGNORECASE)),
    ("missing_by", re.compile(r"expected ':='|expected tactic|unknown tactic '", re.IGNORECASE)),
    ("indent_or_delimiter", re.compile(r"expected end of input|unexpected end of input|unclosed", re.IGNORECASE)),
    ("rewrite_syntax", re.compile(r"tactic 'rewrite' failed, did not find instance|invalid rewrite rule", re.IGNORECASE)),
    ("missing_open", re.compile(r"unknown identifier|unknown constant", re.IGNORECASE)),  # downgraded to semantic if unresolved
]

MECHANICAL_TACTIC_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("unsolved_goals", re.compile(r"unsolved goals", re.IGNORECASE)),
    ("simp_no_progress", re.compile(r"simp made no progress", re.IGNORECASE)),
]

SEMANTIC_ERROR_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("type_mismatch", re.compile(r"type mismatch", re.IGNORECASE)),
    ("failed_instance", re.compile(r"failed to synthesize(?:\s+instance)?", re.IGNORECASE)),
    ("function_expected", re.compile(r"function expected", re.IGNORECASE)),
    ("unknown_identifier", re.compile(r"unknown identifier|unknown constant", re.IGNORECASE)),
    ("application_type_mismatch", re.compile(r"application type mismatch", re.IGNORECASE)),
]


@dataclass
class TriagedError:
    diagnostic: LeanDiagnostic
    classification: str  # "mechanical_syntax" | "mechanical_tactic" | "semantic_error" | "guardrail_violation"
    reason_code: str
    suggested_action: str
    escalation_category: str | None = None
    escalation_question: str | None = None
    candidates: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class TriageSummary:
    items: list[TriagedError]
    has_semantic_errors: bool
    has_guardrail_violations: bool
    can_auto_repair: bool


def _extract_unknown_ident(msg: str) -> str | None:
    m = re.search(r"unknown (?:identifier|constant)\s+'([^']+)'", msg)
    return m.group(1) if m else None


def classify_diagnostic(
    diag: LeanDiagnostic,
    header_end_line: int = 0,
    env_resolver: Any | None = None,
    retries_remaining: int = 3,
) -> TriagedError:
    """Classify a single Lean 4 error diagnostic deterministically."""
    msg = diag.message

    # Any error on or before the locked theorem header is a guardrail/semantic issue,
    # never auto-mutated silently during body repair.
    if header_end_line > 0 and 0 < diag.line <= header_end_line:
        return TriagedError(
            diagnostic=diag,
            classification="guardrail_violation",
            reason_code="error_in_locked_header",
            suggested_action="Escalate to user as header change request; do not mutate locked theorem signature.",
            escalation_category="header_change_request",
            escalation_question=f"Lean reported an error in the locked theorem header (line {diag.line}): {msg}",
        )

    # Unknown identifier: mechanical ONLY if env_resolver finds one exact/unambiguous symbol to `open`.
    if re.search(r"unknown (?:identifier|constant)", msg, re.IGNORECASE):
        ident = _extract_unknown_ident(msg) or ""
        if env_resolver is not None and ident:
            res = env_resolver.resolve_phrase(ident, limit=5)
            if res.get("status") == "resolved" and res.get("best_name"):
                return TriagedError(
                    diagnostic=diag,
                    classification="mechanical_syntax",
                    reason_code="missing_namespace_open",
                    suggested_action=f"Qualify `{ident}` as `{res['best_name']}` (or add matching `open`).",
                    candidates=res.get("candidates", []),
                )
            if res.get("status") == "ambiguous":
                return TriagedError(
                    diagnostic=diag,
                    classification="semantic_error",
                    reason_code="ambiguous_identifier",
                    suggested_action="Ask user to pick between multiple matching Lean declarations.",
                    escalation_category="multiple_mathlib_matches",
                    escalation_question=f"Identifier `{ident}` matched multiple Lean declarations. Which should be used?",
                    candidates=res.get("candidates", []),
                )
        return TriagedError(
            diagnostic=diag,
            classification="semantic_error",
            reason_code="unknown_identifier",
            suggested_action="Ask user to supply the intended definition or lemma name.",
            escalation_category="semantic_verification_error",
            escalation_question=f"Lean cannot find `{ident or 'identifier'}`: {msg}",
        )

    # Check mechanical syntax issues first (excluding generic unknown identifier already handled).
    for code, pat in MECHANICAL_SYNTAX_PATTERNS:
        if code == "missing_open":
            continue
        if pat.search(msg):
            if retries_remaining > 0:
                return TriagedError(
                    diagnostic=diag,
                    classification="mechanical_syntax",
                    reason_code=code,
                    suggested_action="Attempt bounded mechanical syntax repair.",
                )
            return TriagedError(
                diagnostic=diag,
                classification="semantic_error",
                reason_code=f"{code}_exhausted",
                suggested_action="Mechanical syntax retries exhausted; escalate to user.",
                escalation_category="semantic_verification_error",
                escalation_question=f"Could not auto-repair syntax error after retries: {msg}",
            )

    # Unsolved goals / simp made no progress: auto-try routine tactic repair while budget remains.
    for code, pat in MECHANICAL_TACTIC_PATTERNS:
        if pat.search(msg):
            if retries_remaining > 0:
                return TriagedError(
                    diagnostic=diag,
                    classification="mechanical_tactic",
                    reason_code=code,
                    suggested_action="Try routine tactic completion or rewrite cleanup.",
                )
            return TriagedError(
                diagnostic=diag,
                classification="semantic_error",
                reason_code="unjustified_remaining_goal",
                suggested_action="Escalate remaining proof obligation to user (supply lemma, mark `sorry`, or add `axiom`).",
                escalation_category="unjustified_step",
                escalation_question=(
                    f"Proof left an unsolved goal after automatic repair attempts:\n{msg}\n"
                    "Choose to supply a lemma/hint, mark this step as `sorry`, or introduce an axiom."
                ),
            )

    # Explicit semantic errors.
    for code, pat in SEMANTIC_ERROR_PATTERNS:
        if pat.search(msg):
            return TriagedError(
                diagnostic=diag,
                classification="semantic_error",
                reason_code=code,
                suggested_action="Escalate to user as a semantic clarification prompt.",
                escalation_category="semantic_verification_error",
                escalation_question=(
                    f"Lean reported a semantic error (`{code}`):\n{msg}\n"
                    "This may indicate a missing hypothesis, wrong domain/type, or missing lemma."
                ),
            )

    # Conservative default: do not hide or endlessly retry unfamiliar errors.
    return TriagedError(
        diagnostic=diag,
        classification="semantic_error",
        reason_code="unclassified_error",
        suggested_action="Escalate unrecognized error to user.",
        escalation_category="semantic_verification_error",
        escalation_question=f"Lean verification failed: {msg}",
    )


def triage_diagnostics(
    diagnostics: list[LeanDiagnostic],
    header_end_line: int = 0,
    env_resolver: Any | None = None,
    retries_remaining: int = 3,
) -> TriageSummary:
    """Classify all error-severity diagnostics and determine whether auto-repair may run."""
    errors = [d for d in diagnostics if d.severity == "error"]
    items = [
        classify_diagnostic(
            d,
            header_end_line=header_end_line,
            env_resolver=env_resolver,
            retries_remaining=retries_remaining,
        )
        for d in errors
    ]
    has_semantic = any(i.classification == "semantic_error" for i in items)
    has_guardrail = any(i.classification == "guardrail_violation" for i in items)
    has_mechanical = any(i.classification in ("mechanical_syntax", "mechanical_tactic") for i in items)
    return TriageSummary(
        items=items,
        has_semantic_errors=has_semantic,
        has_guardrail_violations=has_guardrail,
        can_auto_repair=(has_mechanical and not has_semantic and not has_guardrail and retries_remaining > 0),
    )
