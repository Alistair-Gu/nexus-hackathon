"""Entity & Claim Extractor: Human Proof (Markdown/LaTeX or plain English) -> DraftIR.

Supports:
  - LLM-backed structured extraction (Gemini / OpenAI-compatible via `llm_client.py`)
  - Deterministic offline parser (`backend='none'`) for short statements & CI tests
"""

from __future__ import annotations

import re
from typing import Any

from draft_ir import (
    DefinitionRef,
    DraftHypothesis,
    DraftIR,
    DraftParameter,
    DraftQuantifier,
    DraftStep,
    DraftTheorem,
    TextSpan,
    draft_ir_from_dict,
    validate_draft_ir_payload,
)
from llm_client import LLMNotConfiguredError, call_llm_json, choose_backend


LATEX_REPLACEMENTS: list[tuple[str, str]] = [
    (r"\forall", "∀"),
    (r"\exists", "∃"),
    (r"\mathbb{N}", "ℕ"),
    (r"\mathbb{Z}", "ℤ"),
    (r"\mathbb{Q}", "ℚ"),
    (r"\mathbb{R}", "ℝ"),
    (r"\mathbb{C}", "ℂ"),
    (r"\leq", "≤"),
    (r"\le", "≤"),
    (r"\geq", "≥"),
    (r"\ge", "≥"),
    (r"\neq", "≠"),
    (r"\neg", "¬"),
    (r"\ne", "≠"),
    (r"\cdot", "*"),
    (r"\times", "*"),
    (r"\rightarrow", "→"),
    (r"\to", "→"),
    (r"\implies", "→"),
    (r"\iff", "↔"),
    (r"\notin", "∉"),
    (r"\in", "∈"),
    (r"\subseteq", "⊆"),
    (r"\subset", "⊂"),
    (r"\land", "∧"),
    (r"\lor", "∨"),
]
_LATEX_REPLACEMENT_RES: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(re.escape(src) + (r"(?![a-zA-Z])" if src[-1:].isalpha() else "")),
        dst,
    )
    for src, dst in LATEX_REPLACEMENTS
]

# Keywords/tokens we should never treat as free mathematical variables.
# Single-letter math variables (including `a`) are kept during quantifier/math parsing.
ENGLISH_ARTICLES_ONLY = {"a", "I"}

RESERVED_WORDS = {
    "for", "all", "every", "any", "there", "exists", "some", "let", "be", "fix",
    "assume", "suppose", "given", "if", "then", "else", "and", "or", "not", "true",
    "false", "by", "proof", "theorem", "lemma", "claim", "show", "prove", "such",
    "that", "with", "where", "we", "have", "holds", "clearly", "obviously", "is",
    "are", "an", "the", "of", "in", "on", "to", "from", "since", "because",
    "natural", "number", "numbers", "integer", "integers", "real", "reals",
    "rational", "rationals", "complex", "group", "ring", "field", "set", "sequence",
    "continuous", "bounded", "compact", "prime", "order", "increasing", "decreasing",
    "subset", "finite", "infinite", "non", "zero", "positive", "negative", "nonzero",
    "nat", "int", "rat", "real", "bool", "prop", "type", "sort", "list", "finset",
    "sqrt", "log", "ln", "sin", "cos", "exp", "abs", "card", "det", "rank",
    "Nat", "Int", "Rat", "Bool", "Prop", "Type", "Set", "List", "Finset", "Group",
    "Ring", "Field", "CommRing", "AddCommGroup", "AddCommSemigroup",
}

KNOWN_TYPE_MAP: dict[str, str] = {
    "nat": "Nat",
    "ℕ": "Nat",
    "natural number": "Nat",
    "natural numbers": "Nat",
    "int": "Int",
    "ℤ": "Int",
    "integer": "Int",
    "integers": "Int",
    "rat": "Rat",
    "ℚ": "Rat",
    "rational": "Rat",
    "rationals": "Rat",
    "real": "ℝ",
    "ℝ": "ℝ",
    "real number": "ℝ",
    "real numbers": "ℝ",
    "bool": "Bool",
    "prop": "Prop",
    "type": "Type",
    "complex": "ℂ",
    "ℂ": "ℂ",
}

TYPE_ANNOTATION_RE = re.compile(
    r"\b([a-zA-Z_][a-zA-Z0-9_']*(?:\s*,\s*[a-zA-Z_][a-zA-Z0-9_']*)*)\s*(?::|∈|\\in)\s*"
    r"(ℕ|ℤ|ℚ|ℝ|ℂ|Nat|Int|Rat|Bool|Prop|Type|\\mathbb\{[NZQRC]\})"
)
QUANTIFIER_RE = re.compile(
    r"(?:∀|for\s+all|for\s+every|given\s+any)\s+([^,.:]+?)(?=\s*(?:,|such\s+that|:|\.|$))",
    re.IGNORECASE,
)
EXISTS_RE = re.compile(
    r"(?:∃|there\s+exists)\s+([^,.:]+?)(?=\s*(?:,|such\s+that|:|\.|$))",
    re.IGNORECASE,
)
PHRASE_CONCEPTS = (
    "natural number",
    "group of order",
    "bounded sequence",
    "continuous function",
    "continuous",
    "bounded",
    "compact",
    "prime number",
    "prime",
    "increasing",
    "decreasing",
    "ring",
    "subset",
    "sequence",
    "converges",
    "convergent",
    "differentiable",
    "invertible",
)
ASSUME_HYP_RE = re.compile(
    r"\b(?:assume|suppose|given|if)\s+([^,.;]+?)(?=\s*(?:,?\s*then\b|[,.;]|$))",
    re.IGNORECASE,
)
PROOF_SPLIT_RE = re.compile(
    r"(?:^|(?<=[.!?\n])\s+)(?:#+\s*)?(?:\*\*)?proof(?:\*\*)?\s*[:.]\s*",
    re.IGNORECASE | re.MULTILINE,
)
EXPLICIT_NAME_RE = re.compile(
    r"^\s*(?:#+\s*)?(?:\*\*)?(?:theorem|lemma|proposition|claim)\s+([a-zA-Z_][a-zA-Z0-9_']*)\s*[:.]?",
    re.IGNORECASE,
)
FRAC_RE = re.compile(r"\\frac\{([^{}]+)\}\{([^{}]+)\}")


def normalize_math_text(text: str) -> str:
    """Normalize common LaTeX macros into Unicode/Lean-friendly math notation."""
    out = text.strip()
    out = FRAC_RE.sub(r"(\1) / (\2)", out)
    for pattern, dst in _LATEX_REPLACEMENT_RES:
        out = pattern.sub(dst, out)
    # Remove single/double dollar delimiters used in inline/display LaTeX.
    out = out.replace("$$", "").replace("$", "")
    # Normalize `·` and whitespace.
    out = " ".join(out.split())
    return out


def _suggest_theorem_name(statement: str, fallback_idx: int) -> str:
    m = EXPLICIT_NAME_RE.match(statement)
    if m:
        return m.group(1)
    tokens = re.findall(r"[a-zA-Z]+", statement.lower())
    filtered = [t for t in tokens if t not in RESERVED_WORDS and len(t) > 1]
    if filtered:
        return "_".join(filtered[:4]) + f"_{fallback_idx}"
    return f"theorem_draft_{fallback_idx}"


def _extract_math_var_candidates(expr: str) -> list[str]:
    """Identify likely single-letter or primed math variables in an expression."""
    out: list[str] = []
    # Strip backticked Lean identifiers or words inside known function names.
    for m in re.finditer(r"\b([a-zA-Z][a-zA-Z0-9_']*)\b", expr):
        tok = m.group(1)
        if tok in RESERVED_WORDS or tok.lower() in RESERVED_WORDS:
            continue
        # Filter English article "a" / pronoun "I" when followed by a plain English word.
        if tok in ENGLISH_ARTICLES_ONLY:
            after = expr[m.end() :].lstrip()
            if re.match(r"^[a-z]{2,}\b", after):
                continue
        if len(tok) == 1 and tok.isalpha():
            if tok not in out:
                out.append(tok)
    return out


def _line_span_for(text: str, needle: str) -> TextSpan:
    idx = text.find(needle)
    if idx < 0:
        return TextSpan(1, 0, max(1, len(text.splitlines())), 0)
    prefix = text[:idx]
    start_line = prefix.count("\n") + 1
    start_col = len(prefix.rsplit("\n", 1)[-1])
    end_idx = idx + len(needle)
    end_prefix = text[:end_idx]
    end_line = end_prefix.count("\n") + 1
    end_col = len(end_prefix.rsplit("\n", 1)[-1])
    return TextSpan(start_line, start_col, end_line, end_col)


def _split_statement_and_proof(source_text: str) -> tuple[str, str]:
    # Treat common LaTeX theorem environments like their plain-text equivalents.
    # In particular, map the proof environment opener to the same delimiter used
    # by the offline parser, then discard theorem/document wrapper commands.
    normalized = re.sub(r"\\begin\{proof\}\*?", "Proof:", source_text, flags=re.IGNORECASE)
    normalized = re.sub(r"\\end\{proof\}\*?", "", normalized, flags=re.IGNORECASE)
    normalized = re.sub(
        r"\\(?:begin|end)\{(?:theorem|lemma|proposition|claim|document)\}\*?(?:\[[^\]]*\])?",
        "",
        normalized,
        flags=re.IGNORECASE,
    )
    match = PROOF_SPLIT_RE.search(normalized)
    if not match:
        return normalized.strip(), ""
    stmt = normalized[: match.start()].strip()
    proof = normalized[match.end() :].strip()
    return stmt, proof


def _split_proof_steps(proof_text: str) -> list[str]:
    if not proof_text.strip():
        return []
    # Split on numbered lines, bullets, or sentence boundaries.
    lines = [ln.strip() for ln in proof_text.splitlines() if ln.strip()]
    if len(lines) > 1:
        cleaned = [re.sub(r"^(?:[-*•]|\d+[.)])\s*", "", ln).strip() for ln in lines]
        return [c for c in cleaned if c]
    parts = re.split(r"(?<=[.!?])\s+", proof_text.strip())
    return [p.strip() for p in parts if p.strip()]


def parse_human_proof_offline(
    source_text: str,
    session_id: str = "",
    source_format: str = "markdown_latex",
) -> DraftIR:
    """Deterministic offline extractor for short statements and proof outlines.

    Intentionally conservative: never guesses missing types or implicit hypotheses.
    """
    stmt_raw, proof_raw = _split_statement_and_proof(source_text)
    stmt_norm = normalize_math_text(stmt_raw)
    stmt_clean = EXPLICIT_NAME_RE.sub("", stmt_norm).strip()
    # Strip trailing period for goal readability.
    stmt_clean_noperiod = stmt_clean.rstrip(".")

    # 1. Explicit type annotations (e.g. `x : ℕ`, `x, y ∈ ℝ`).
    typed_vars: dict[str, str] = {}
    for vars_part, ty_raw in TYPE_ANNOTATION_RE.findall(stmt_raw):
        ty_norm = normalize_math_text(ty_raw)
        mapped = KNOWN_TYPE_MAP.get(ty_norm.lower(), KNOWN_TYPE_MAP.get(ty_norm, ty_norm))
        for v in vars_part.split(","):
            name = v.strip()
            if name and name.isidentifier() and name not in RESERVED_WORDS:
                typed_vars[name] = mapped

    # 2. Explicit quantifiers.
    quantifiers: list[DraftQuantifier] = []
    q_vars_all: list[str] = []
    for q_kind, pattern in (("forall", QUANTIFIER_RE), ("exists", EXISTS_RE)):
        for m in pattern.finditer(stmt_clean_noperiod):
            raw_group = m.group(1)
            # Strip trailing type annotation inside the quantifier clause.
            raw_group_vars = re.split(r"[:∈]", raw_group, maxsplit=1)[0]
            qvars: list[str] = []
            for tok in re.split(r"[,\s]+", raw_group_vars):
                tok = tok.strip()
                if (
                    tok
                    and tok.isidentifier()
                    and tok not in RESERVED_WORDS
                    and tok.lower() not in RESERVED_WORDS
                ):
                    if tok not in qvars:
                        qvars.append(tok)
                    if tok not in q_vars_all:
                        q_vars_all.append(tok)
            if qvars:
                quantifiers.append(
                    DraftQuantifier(
                        kind=q_kind,
                        vars=qvars,
                        span=_line_span_for(source_text, m.group(0)),
                    )
                )

    # 3. Goal clause extraction: take the expression after quantifier/hypothesis prefixes.
    goal_raw = stmt_clean_noperiod
    prove_match = re.search(
        r"(?:[;,]\s*)?\b(?:prove|show)\s+(?:that\s+)?(.+)$",
        goal_raw,
        re.IGNORECASE,
    )
    then_match = re.search(r"\bthen\s+(.+)$", goal_raw, re.IGNORECASE)
    if prove_match:
        goal_raw = prove_match.group(1).strip()
    elif then_match:
        goal_raw = then_match.group(1).strip()
    elif "," in goal_raw:
        # Handle "For all x, y, x + y = y + x" -> last clause containing a relation.
        clauses = [c.strip() for c in goal_raw.split(",") if c.strip()]
        rel_clauses = [c for c in clauses if re.search(r"[=<>≤≥≠∈⊆⊂/+\-*]", c)]
        if rel_clauses:
            goal_raw = rel_clauses[-1]

    # 4. Collect explicit parameters (quantified + typed + free single-letter vars in goal).
    param_names: list[str] = []
    for name in list(typed_vars.keys()) + q_vars_all + _extract_math_var_candidates(goal_raw):
        if name not in param_names:
            param_names.append(name)

    parameters: list[DraftParameter] = []
    for idx, name in enumerate(param_names, start=1):
        ty = typed_vars.get(name)
        parameters.append(
            DraftParameter(
                id=f"param_{idx}",
                name=name,
                role="variable",
                binder_kind="explicit",
                type_expr=ty,
                type_source="explicit_input" if ty else "gap",
                span=_line_span_for(source_text, name),
            )
        )

    # 5. Extract explicit hypotheses (e.g., "assume b ≠ 0", "if x > 0").
    hypotheses: list[DraftHypothesis] = []
    for idx, m in enumerate(ASSUME_HYP_RE.finditer(stmt_clean_noperiod), start=1):
        h_text = m.group(1).strip()
        if not h_text:
            continue
        h_text = re.sub(
            r"\s*(?::|∈)\s*(?:ℕ|ℤ|ℚ|ℝ|ℂ|Nat|Int|Rat|Bool|Prop|Type)\b",
            "",
            h_text,
            flags=re.IGNORECASE,
        ).strip()
        lean_expr = None
        if re.search(r"[=<>≤≥≠]", h_text):
            lean_expr = h_text
        hypotheses.append(
            DraftHypothesis(
                id=f"h_{idx}",
                name=f"h{idx}",
                raw_text=h_text,
                lean_expr=lean_expr,
                source="explicit_input",
                span=_line_span_for(source_text, h_text),
            )
        )

    # 6. Concept / definition mentions for gap checking & Phase 3 Mathlib resolution.
    lower_stmt = stmt_norm.lower()
    defs: list[DefinitionRef] = []
    seen_phrases: set[str] = set()
    for phrase in PHRASE_CONCEPTS:
        if re.search(rf"\b{re.escape(phrase)}\b", lower_stmt):
            # Skip sub-phrase if a longer phrase containing it already matched.
            if any(phrase in sp for sp in seen_phrases):
                continue
            seen_phrases.add(phrase)
            defs.append(
                DefinitionRef(
                    id=f"ref_{len(defs) + 1}",
                    phrase=phrase,
                    status="unresolved",
                    span=_line_span_for(source_text, phrase),
                )
            )

    # 7. Proof steps.
    steps: list[DraftStep] = []
    for idx, step_text in enumerate(_split_proof_steps(proof_raw), start=1):
        low = step_text.lower()
        cited = re.findall(r"`([A-Za-z_][A-Za-z0-9_.']*)`", step_text)
        handwave = any(
            cue in low
            for cue in (
                "clearly",
                "obviously",
                "trivially",
                "by symmetry",
                "without loss of generality",
                "wlog",
                "it is easy to see",
                "easy to see",
                "evidently",
            )
        )
        status = "justified" if (cited and not handwave) else "unjustified"
        steps.append(
            DraftStep(
                id=f"draft_thm_1.s{idx}",
                kind="induction" if "induction" in low else ("cases" if "case" in low else "claim"),
                human_text=step_text,
                span=_line_span_for(source_text, step_text),
                justification_status=status,
                cited_lemmas=cited,
            )
        )

    # Populate `goal_expr_lean` only when the goal already looks like a clean formula.
    goal_lean = None
    if re.search(r"[=<>≤≥≠]", goal_raw):
        goal_lean = goal_raw

    thm = DraftTheorem(
        id="draft_thm_1",
        suggested_name=_suggest_theorem_name(stmt_raw, 1),
        span=_line_span_for(source_text, stmt_raw),
        parameters=parameters,
        hypotheses=hypotheses,
        definitions_referenced=defs,
        goal_expr_raw=goal_raw,
        goal_expr_lean=goal_lean,
        quantifiers=quantifiers,
        steps=steps,
    )

    return DraftIR(
        session_id=session_id,
        source_format=source_format,
        source_text=source_text,
        theorems=[thm],
    )


def _build_parser_prompt(source_text: str, source_format: str) -> tuple[str, str]:
    system_prompt = (
        "You are a strict mathematical Entity & Claim Extractor for Lean 4 autoformalization.\n"
        "CRITICAL RULE — NO SILENT ASSUMPTIONS:\n"
        "1. NEVER guess missing types (e.g., if `x, y` have no type in the text, emit `type_expr: null` and `type_source: \"gap\"`).\n"
        "2. ALWAYS list every quantified or free variable from the theorem statement in `parameters` (e.g., for `∀ n ∈ ℕ, 0 + n = n`, emit `{\"name\": \"n\", \"type_expr\": \"Nat\", \"type_source\": \"explicit_input\"}`).\n"
        "3. NEVER invent implicit hypotheses (e.g., do NOT add `b ≠ 0` unless explicitly written).\n"
        "4. If the input has NO proof section (`\\begin{proof}` or `Proof:`), emit `\"steps\": []`. NEVER copy the theorem statement into `steps`.\n"
        "5. Mark any hand-waved or uncited proof step with `justification_status: \"unjustified\"`.\n"
        "6. Record every named mathematical concept (e.g., `continuous`, `bounded sequence`, `group of order n`) in `definitions_referenced` with `status: \"unresolved\"`.\n"
        "7. Output ONLY valid JSON matching the DraftIR schema:\n"
        '{\n'
        '  "imports": [],\n'
        '  "opens": [],\n'
        '  "theorems": [{\n'
        '    "id": "draft_thm_1",\n'
        '    "suggested_name": "snake_case_name",\n'
        '    "parameters": [{"id": "param_1", "name": "x", "role": "variable", "binder_kind": "explicit", "type_expr": null, "type_source": "gap"}],\n'
        '    "hypotheses": [{"id": "h_1", "name": "h1", "raw_text": "...", "lean_expr": null, "source": "explicit_input"}],\n'
        '    "typeclasses": [],\n'
        '    "definitions_referenced": [{"id": "ref_1", "phrase": "...", "resolved_lean_name": null, "status": "unresolved"}],\n'
        '    "goal_expr_raw": "...",\n'
        '    "goal_expr_lean": null,\n'
        '    "quantifiers": [{"kind": "forall", "vars": ["x"]}],\n'
        '    "steps": [{"id": "draft_thm_1.s1", "kind": "claim", "human_text": "...", "justification_status": "unjustified", "cited_lemmas": []}]\n'
        '  }]\n'
        '}'
    )
    user_prompt = (
        f"Source format: {source_format}\n\n"
        f"Input proof/statement:\n{source_text}\n"
    )
    return system_prompt, user_prompt


def parse_human_proof(
    source_text: str,
    session_id: str = "",
    source_format: str = "markdown_latex",
    backend: str = "auto",
    model: str | None = None,
) -> DraftIR:
    """Parse a human statement/proof into a `DraftIR`.

    Uses the configured LLM backend when available; otherwise uses the
    deterministic offline extractor.
    """
    chosen = choose_backend(backend)
    if chosen == "none":
        return parse_human_proof_offline(
            source_text,
            session_id=session_id,
            source_format=source_format,
        )

    system_prompt, user_prompt = _build_parser_prompt(source_text, source_format)
    try:
        payload = call_llm_json(
            system_prompt,
            user_prompt,
            backend=chosen,
            model=model,
            schema_validator=validate_draft_ir_payload,
            max_retries=1,
        )
    except LLMNotConfiguredError:
        return parse_human_proof_offline(
            source_text,
            session_id=session_id,
            source_format=source_format,
        )

    payload.setdefault("session_id", session_id)
    payload.setdefault("source_format", source_format)
    payload.setdefault("source_text", source_text)
    draft = draft_ir_from_dict(payload)
    # Normalize `type_source` defensively so missing types are always flagged.
    has_proof_section = bool(
        re.search(r"\\begin\{proof\}", source_text, re.IGNORECASE)
        or PROOF_SPLIT_RE.search(source_text)
    )
    for thm in draft.theorems:
        for param in thm.parameters:
            if not param.type_expr:
                param.type_source = "gap"
        if not has_proof_section and thm.steps:
            thm.steps = []
    return draft
