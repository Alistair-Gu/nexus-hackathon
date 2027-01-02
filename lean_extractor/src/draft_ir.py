"""Shared JSON contracts and state-machine schemas for Phase 2 & Phase 3."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SCHEMA_VERSION = "1.0"

SESSION_STATES = (
    "PARSING",
    "GAP_DETECTION",
    "AWAITING_USER_CLARIFICATION",
    "HEADER_SYNTHESIS",
    "HEADER_VERIFICATION",
    "HEADER_VERIFIED",
    "BODY_SYNTHESIS",
    "BODY_VERIFICATION",
    "AUTO_REPAIRING",
    "COMPLETE",
    "FAILED",
)

GAP_CATEGORIES = (
    "goal_translation",
    "missing_type",
    "implicit_hypothesis",
    "ambiguous_definition",
    "multiple_mathlib_matches",
    "unjustified_step",
    "semantic_verification_error",
    "header_change_request",
)

RESOLUTION_KINDS = (
    "option",
    "free_text",
    "allow_sorry",
    "add_axiom",
    "supply_lemma",
    "skip_deferred",
    "replace_header",
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def make_header_hash(name: str, binders: list[dict[str, str]], elaborated_type: str) -> str:
    canonical = json.dumps(
        {"name": name, "binders": binders, "type": " ".join(elaborated_type.split())},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass
class TextSpan:
    start_line: int = 1
    start_col: int = 0
    end_line: int = 1
    end_col: int = 0

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> TextSpan:
        if not data:
            return cls()
        return cls(
            start_line=int(data.get("start_line", 1)),
            start_col=int(data.get("start_col", 0)),
            end_line=int(data.get("end_line", 1)),
            end_col=int(data.get("end_col", 0)),
        )


@dataclass
class DraftParameter:
    id: str
    name: str
    role: str = "variable"  # "variable" | "type_param"
    binder_kind: str = "explicit"  # "explicit" | "implicit" | "instance"
    type_expr: str | None = None
    type_source: str = "gap"  # "explicit_input" | "user_resolved" | "gap"
    span: TextSpan = field(default_factory=TextSpan)


@dataclass
class DraftHypothesis:
    id: str
    name: str
    raw_text: str
    lean_expr: str | None = None
    source: str = "explicit_input"  # "explicit_input" | "user_resolved"
    span: TextSpan = field(default_factory=TextSpan)


@dataclass
class DefinitionRef:
    id: str
    phrase: str
    resolved_lean_name: str | None = None
    candidates: list[dict[str, Any]] = field(default_factory=list)
    status: str = "unresolved"  # "resolved" | "ambiguous" | "unresolved"
    span: TextSpan = field(default_factory=TextSpan)


@dataclass
class DraftQuantifier:
    kind: str  # "forall" | "exists"
    vars: list[str] = field(default_factory=list)
    span: TextSpan = field(default_factory=TextSpan)


@dataclass
class DraftStep:
    id: str
    kind: str = "claim"  # "assumption" | "claim" | "calc" | "induction" | "cases" | "conclusion"
    human_text: str = ""
    span: TextSpan = field(default_factory=TextSpan)
    justification_status: str = "unjustified"  # "justified" | "unjustified" | "user_sorry" | "user_axiom"
    cited_lemmas: list[str] = field(default_factory=list)
    user_hint: str | None = None
    children: list[DraftStep] = field(default_factory=list)


@dataclass
class DraftTheorem:
    id: str
    suggested_name: str
    span: TextSpan = field(default_factory=TextSpan)
    parameters: list[DraftParameter] = field(default_factory=list)
    hypotheses: list[DraftHypothesis] = field(default_factory=list)
    typeclasses: list[str] = field(default_factory=list)
    definitions_referenced: list[DefinitionRef] = field(default_factory=list)
    goal_expr_raw: str = ""
    goal_expr_lean: str | None = None
    quantifiers: list[DraftQuantifier] = field(default_factory=list)
    steps: list[DraftStep] = field(default_factory=list)
    open_gap_ids: list[str] = field(default_factory=list)


@dataclass
class DraftIR:
    schema_version: str = SCHEMA_VERSION
    session_id: str = ""
    source_format: str = "markdown_latex"
    source_text: str = ""
    imports: list[str] = field(default_factory=list)
    opens: list[str] = field(default_factory=list)
    theorems: list[DraftTheorem] = field(default_factory=list)


@dataclass
class GapOption:
    id: str
    label: str
    patch: dict[str, Any] = field(default_factory=dict)


@dataclass
class GapResolution:
    kind: str  # see RESOLUTION_KINDS
    value: Any = None
    option_id: str | None = None
    target_step_id: str | None = None
    axiom_name: str | None = None
    axiom_type: str | None = None
    lemma_text: str | None = None
    resolved_at: str = field(default_factory=utc_now_iso)


@dataclass
class Gap:
    id: str
    category: str
    question: str
    target_ref: str
    trigger_text: str
    severity: str = "blocking"  # "blocking" | "info"
    status: str = "open"  # "open" | "resolved"
    origin: str = "deterministic_checker"  # "parser" | "deterministic_checker" | "env_resolver" | "verification"
    span: TextSpan = field(default_factory=TextSpan)
    options: list[GapOption] = field(default_factory=list)
    allow_free_text: bool = True
    resolution: GapResolution | None = None
    dedup_key: str = ""


@dataclass
class TraceLink:
    human_ref: str
    human_span: TextSpan
    lean_ref: str
    lean_span: TextSpan


@dataclass
class HeaderLock:
    theorem_id: str
    name: str
    binders: list[dict[str, str]]
    elaborated_type: str
    conclusion: str
    header_code: str
    sha256: str


@dataclass
class ApprovedAxiom:
    name: str
    type_expr: str
    source_gap_id: str


@dataclass
class ClarificationSession:
    session_id: str
    state: str = "PARSING"
    draft_ir: DraftIR = field(default_factory=DraftIR)
    gaps: list[Gap] = field(default_factory=list)
    resolution_history: list[dict[str, Any]] = field(default_factory=list)
    header_locks: dict[str, HeaderLock] = field(default_factory=dict)
    approved_sorry_steps: list[str] = field(default_factory=list)
    approved_axioms: list[ApprovedAxiom] = field(default_factory=list)
    skeleton_path: str | None = None
    skeleton_code: str = ""
    proof_path: str | None = None
    proof_code: str = ""
    trace_map: list[TraceLink] = field(default_factory=list)
    repair_attempts: list[dict[str, Any]] = field(default_factory=list)
    last_verification: dict[str, Any] | None = None
    error_message: str | None = None
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)
    header_overrides: dict[str, str] = field(default_factory=dict)

    def blocking_open_gaps(self) -> list[Gap]:
        return [g for g in self.gaps if g.status == "open" and g.severity == "blocking"]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def save(self, path: Path) -> Path:
        self.updated_at = utc_now_iso()
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.to_dict(), indent=2, ensure_ascii=False) + "\n"
        tmp = path.with_name(f".{path.name}.{os.getpid()}.{id(self)}.tmp")
        try:
            tmp.write_text(payload, encoding="utf-8")
            tmp.replace(path)
        finally:
            if tmp.exists():
                tmp.unlink(missing_ok=True)
        return path

    @classmethod
    def load(cls, path: Path) -> ClarificationSession:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return session_from_dict(raw)


def _step_from_dict(raw: dict[str, Any]) -> DraftStep:
    return DraftStep(
        id=str(raw.get("id", "")),
        kind=str(raw.get("kind", "claim")),
        human_text=str(raw.get("human_text", "")),
        span=TextSpan.from_dict(raw.get("span")),
        justification_status=str(raw.get("justification_status", "unjustified")),
        cited_lemmas=[str(x) for x in raw.get("cited_lemmas", [])],
        user_hint=raw.get("user_hint"),
        children=[_step_from_dict(c) for c in raw.get("children", []) if isinstance(c, dict)],
    )


def draft_ir_from_dict(raw: dict[str, Any]) -> DraftIR:
    theorems: list[DraftTheorem] = []
    for t in raw.get("theorems", []):
        if not isinstance(t, dict):
            continue
        params = [
            DraftParameter(
                id=str(p.get("id", "")),
                name=str(p.get("name", "")),
                role=str(p.get("role", "variable")),
                binder_kind=str(p.get("binder_kind", "explicit")),
                type_expr=p.get("type_expr"),
                type_source=str(p.get("type_source", "gap" if not p.get("type_expr") else "explicit_input")),
                span=TextSpan.from_dict(p.get("span")),
            )
            for p in t.get("parameters", [])
            if isinstance(p, dict)
        ]
        hyps = [
            DraftHypothesis(
                id=str(h.get("id", "")),
                name=str(h.get("name", "")),
                raw_text=str(h.get("raw_text", "")),
                lean_expr=h.get("lean_expr"),
                source=str(h.get("source", "explicit_input")),
                span=TextSpan.from_dict(h.get("span")),
            )
            for h in t.get("hypotheses", [])
            if isinstance(h, dict)
        ]
        defs = [
            DefinitionRef(
                id=str(d.get("id", "")),
                phrase=str(d.get("phrase", "")),
                resolved_lean_name=d.get("resolved_lean_name"),
                candidates=list(d.get("candidates", [])),
                status=str(d.get("status", "unresolved")),
                span=TextSpan.from_dict(d.get("span")),
            )
            for d in t.get("definitions_referenced", [])
            if isinstance(d, dict)
        ]
        quants = [
            DraftQuantifier(
                kind=str(q.get("kind", "forall")),
                vars=[str(v) for v in q.get("vars", [])],
                span=TextSpan.from_dict(q.get("span")),
            )
            for q in t.get("quantifiers", [])
            if isinstance(q, dict)
        ]
        steps = [_step_from_dict(s) for s in t.get("steps", []) if isinstance(s, dict)]
        theorems.append(
            DraftTheorem(
                id=str(t.get("id", "")),
                suggested_name=str(t.get("suggested_name", t.get("id", "theorem_draft"))),
                span=TextSpan.from_dict(t.get("span")),
                parameters=params,
                hypotheses=hyps,
                typeclasses=[str(tc) for tc in t.get("typeclasses", [])],
                definitions_referenced=defs,
                goal_expr_raw=str(t.get("goal_expr_raw", "")),
                goal_expr_lean=t.get("goal_expr_lean"),
                quantifiers=quants,
                steps=steps,
                open_gap_ids=[str(g) for g in t.get("open_gap_ids", [])],
            )
        )
    return DraftIR(
        schema_version=str(raw.get("schema_version", SCHEMA_VERSION)),
        session_id=str(raw.get("session_id", "")),
        source_format=str(raw.get("source_format", "markdown_latex")),
        source_text=str(raw.get("source_text", "")),
        imports=[str(i) for i in raw.get("imports", [])],
        opens=[str(o) for o in raw.get("opens", [])],
        theorems=theorems,
    )


def gap_from_dict(raw: dict[str, Any]) -> Gap:
    res_raw = raw.get("resolution")
    resolution: GapResolution | None = None
    if isinstance(res_raw, dict):
        resolution = GapResolution(
            kind=str(res_raw.get("kind", "free_text")),
            value=res_raw.get("value"),
            option_id=res_raw.get("option_id"),
            target_step_id=res_raw.get("target_step_id"),
            axiom_name=res_raw.get("axiom_name"),
            axiom_type=res_raw.get("axiom_type"),
            lemma_text=res_raw.get("lemma_text"),
            resolved_at=str(res_raw.get("resolved_at", utc_now_iso())),
        )
    options = [
        GapOption(
            id=str(o.get("id", "")),
            label=str(o.get("label", "")),
            patch=dict(o.get("patch", {})),
        )
        for o in raw.get("options", [])
        if isinstance(o, dict)
    ]
    return Gap(
        id=str(raw.get("id", "")),
        category=str(raw.get("category", "ambiguous_definition")),
        question=str(raw.get("question", "")),
        target_ref=str(raw.get("target_ref", "")),
        trigger_text=str(raw.get("trigger_text", "")),
        severity=str(raw.get("severity", "blocking")),
        status=str(raw.get("status", "open")),
        origin=str(raw.get("origin", "deterministic_checker")),
        span=TextSpan.from_dict(raw.get("span")),
        options=options,
        allow_free_text=bool(raw.get("allow_free_text", True)),
        resolution=resolution,
        dedup_key=str(raw.get("dedup_key", "")),
    )


def session_from_dict(raw: dict[str, Any]) -> ClarificationSession:
    locks: dict[str, HeaderLock] = {}
    for k, v in (raw.get("header_locks") or {}).items():
        if isinstance(v, dict):
            locks[str(k)] = HeaderLock(
                theorem_id=str(v.get("theorem_id", k)),
                name=str(v.get("name", "")),
                binders=list(v.get("binders", [])),
                elaborated_type=str(v.get("elaborated_type", "")),
                conclusion=str(v.get("conclusion", "")),
                header_code=str(v.get("header_code", "")),
                sha256=str(v.get("sha256", "")),
            )
    approved_axioms = [
        ApprovedAxiom(
            name=str(a.get("name", "")),
            type_expr=str(a.get("type_expr", "")),
            source_gap_id=str(a.get("source_gap_id", "")),
        )
        for a in raw.get("approved_axioms", [])
        if isinstance(a, dict)
    ]
    trace_map = [
        TraceLink(
            human_ref=str(tl.get("human_ref", "")),
            human_span=TextSpan.from_dict(tl.get("human_span")),
            lean_ref=str(tl.get("lean_ref", "")),
            lean_span=TextSpan.from_dict(tl.get("lean_span")),
        )
        for tl in raw.get("trace_map", [])
        if isinstance(tl, dict)
    ]
    return ClarificationSession(
        session_id=str(raw.get("session_id", "")),
        state=str(raw.get("state", "PARSING")),
        draft_ir=draft_ir_from_dict(raw.get("draft_ir") or {}),
        gaps=[gap_from_dict(g) for g in raw.get("gaps", []) if isinstance(g, dict)],
        resolution_history=list(raw.get("resolution_history", [])),
        header_locks=locks,
        header_overrides={
            str(k): str(v)
            for k, v in (raw.get("header_overrides") or {}).items()
        },
        approved_sorry_steps=[str(x) for x in raw.get("approved_sorry_steps", [])],
        approved_axioms=approved_axioms,
        skeleton_path=raw.get("skeleton_path"),
        skeleton_code=str(raw.get("skeleton_code", "")),
        proof_path=raw.get("proof_path"),
        proof_code=str(raw.get("proof_code", "")),
        trace_map=trace_map,
        repair_attempts=list(raw.get("repair_attempts", [])),
        last_verification=raw.get("last_verification"),
        error_message=raw.get("error_message"),
        created_at=str(raw.get("created_at", utc_now_iso())),
        updated_at=str(raw.get("updated_at", utc_now_iso())),
    )


def validate_draft_ir_payload(payload: dict[str, Any]) -> str | None:
    """Validate raw LLM JSON output conforms to DraftIR before acceptance."""
    theorems = payload.get("theorems")
    if not isinstance(theorems, list) or not theorems:
        return "`theorems` must be a non-empty list."
    for idx, thm in enumerate(theorems):
        if not isinstance(thm, dict):
            return f"theorems[{idx}] must be an object."
        if not thm.get("goal_expr_raw"):
            return f"theorems[{idx}].goal_expr_raw is required."
        if not isinstance(thm.get("parameters", []), list):
            return f"theorems[{idx}].parameters must be a list."
        for p_idx, p in enumerate(thm.get("parameters", [])):
            if not isinstance(p, dict) or not p.get("name"):
                return f"theorems[{idx}].parameters[{p_idx}].name is required."
            if not p.get("type_expr") and p.get("type_source") not in (None, "gap"):
                return (
                    f"theorems[{idx}].parameters[{p_idx}] has no `type_expr`, "
                    "so `type_source` must be `\"gap\"`."
                )
    return None
