"""Deterministic 'Ask, Don't Assume' gap checker and synthesis gatekeeper.

Never trusts the LLM's self-reported gaps alone: inspects the `DraftIR`
directly to enforce zero silent assumptions across all 5 outline categories:
  1. missing_type
  2. implicit_hypothesis
  3. ambiguous_definition
  4. multiple_mathlib_matches
  5. unjustified_step
"""

from __future__ import annotations

import re
from typing import Any

from draft_ir import (
    DraftIR,
    DraftStep,
    DraftTheorem,
    Gap,
    GapOption,
)


DIVISION_RE = re.compile(r"\\frac\{|\b÷\b|(?<![/\\])/(?![/*])|\^\{?-1\}?|\binv\b")
SQRT_RE = re.compile(r"\\sqrt|√|\bsqrt\s*\(")
LOG_RE = re.compile(r"\b(?:log|ln)\s*(?:\(|[a-zA-Z0-9])|\\log|\\ln")
SUB_RE = re.compile(r"(?<=[a-zA-Z0-9_)])\s*-\s*(?=[a-zA-Z0-9_(])")
PLACEHOLDER_RE = re.compile(r"\?\?\?|\bTODO\b|<type>|\[unknown\]", re.IGNORECASE)
UNBOUND_VAR_RE = re.compile(r"\b([a-zA-Z])\b")
UNBOUND_SKIP = {"a", "I", "e", "d", "i", "C"}

HANDWAVE_CUES = (
    "clearly",
    "obviously",
    "trivially",
    "by symmetry",
    "without loss of generality",
    "wlog",
    "it is easy to see",
    "easy to see",
    "evidently",
    "plainly",
    "clearly converges",
)

# Controlled glossary of ambiguous mathematical phrases -> explicit choices.
AMBIGUOUS_PHRASES: dict[str, tuple[str, list[dict[str, Any]]]] = {
    "natural number": (
        "Clarify convention for 'natural number': include `0` (`ℕ`) or strictly positive (`n > 0`)?",
        [
            {"id": "nat_zero", "label": "`ℕ` (includes 0)", "patch": {"type_expr": "Nat"}},
            {"id": "nat_pos", "label": "Positive integers (`ℕ` with `0 < n`)", "patch": {"type_expr": "Nat", "add_hypothesis": "0 < n"}},
        ],
    ),
    "group of order": (
        "Clarify finiteness encoding for 'group of order n'.",
        [
            {"id": "fintype_card", "label": "`[Group G] [Fintype G]` with `Fintype.card G = n`", "patch": {"typeclass": "[Group G] [Fintype G]", "add_hypothesis": "Fintype.card G = n"}},
            {"id": "finite_nat_card", "label": "`[Group G] [Finite G]` with `Nat.card G = n`", "patch": {"typeclass": "[Group G] [Finite G]", "add_hypothesis": "Nat.card G = n"}},
        ],
    ),
    "bounded sequence": (
        "Clarify which definition of 'bounded sequence' to use.",
        [
            {"id": "bornology", "label": "`Bornology.IsBounded (Set.range a)` (Mathlib)", "patch": {"lean_name": "Bornology.IsBounded", "import": "Mathlib.Topology.Bornology.Basic"}},
            {"id": "explicit_bound", "label": "`∃ M, ∀ n, |a n| ≤ M` (elementary)", "patch": {"lean_name": "ExistsBound"}},
        ],
    ),
    "bounded": (
        "Clarify which definition of 'bounded' to use (above, below, norm/metric, or Bornology).",
        [
            {"id": "bornology", "label": "`Bornology.IsBounded` (Mathlib)", "patch": {"lean_name": "Bornology.IsBounded", "import": "Mathlib.Topology.Bornology.Basic"}},
            {"id": "bdd_above", "label": "`BddAbove`", "patch": {"lean_name": "BddAbove"}},
            {"id": "bdd_below", "label": "`BddBelow`", "patch": {"lean_name": "BddBelow"}},
            {"id": "explicit_abs", "label": "`∃ M, ∀ x, |f x| ≤ M`", "patch": {"lean_name": "ExistsAbsBound"}},
        ],
    ),
    "ring": (
        "Clarify which ring structure to assume.",
        [
            {"id": "comm_ring", "label": "`[CommRing R]` (commutative with 1)", "patch": {"typeclass": "[CommRing R]"}},
            {"id": "ring", "label": "`[Ring R]` (possibly non-commutative, with 1)", "patch": {"typeclass": "[Ring R]"}},
            {"id": "non_unital", "label": "`[NonUnitalRing R]` (no multiplicative identity required)", "patch": {"typeclass": "[NonUnitalRing R]"}},
        ],
    ),
    "prime": (
        "Clarify which notion of 'prime' to use.",
        [
            {"id": "nat_prime", "label": "`Nat.Prime` (for natural numbers)", "patch": {"lean_name": "Nat.Prime"}},
            {"id": "ring_prime", "label": "`Prime` (general commutative monoid/ring)", "patch": {"lean_name": "Prime"}},
            {"id": "irreducible", "label": "`Irreducible`", "patch": {"lean_name": "Irreducible"}},
        ],
    ),
    "prime number": (
        "Clarify which notion of 'prime number' to use.",
        [
            {"id": "nat_prime", "label": "`Nat.Prime` (natural numbers)", "patch": {"lean_name": "Nat.Prime"}},
            {"id": "int_prime", "label": "`Prime` on `ℤ`", "patch": {"lean_name": "Prime"}},
        ],
    ),
    "increasing": (
        "Clarify whether 'increasing' means weak (`Monotone`, ≤) or strict (`StrictMono`, <).",
        [
            {"id": "monotone", "label": "`Monotone` (non-decreasing, `≤`)", "patch": {"lean_name": "Monotone"}},
            {"id": "strict_mono", "label": "`StrictMono` (strictly increasing, `<`)", "patch": {"lean_name": "StrictMono"}},
        ],
    ),
    "decreasing": (
        "Clarify whether 'decreasing' means weak (`Antitone`, ≥) or strict (`StrictAnti`, >).",
        [
            {"id": "antitone", "label": "`Antitone` (non-increasing, `≥`)", "patch": {"lean_name": "Antitone"}},
            {"id": "strict_anti", "label": "`StrictAnti` (strictly decreasing, `>`)", "patch": {"lean_name": "StrictAnti"}},
        ],
    ),
    "subset": (
        "Clarify set representation for 'subset'.",
        [
            {"id": "set", "label": "`Set α` (possibly infinite)", "patch": {"lean_name": "Set"}},
            {"id": "finset", "label": "`Finset α` (finite set)", "patch": {"lean_name": "Finset"}},
        ],
    ),
    "sequence": (
        "Clarify encoding for 'sequence'.",
        [
            {"id": "nat_fn", "label": "`ℕ → α` (infinite sequence)", "patch": {"lean_name": "NatFun"}},
            {"id": "list", "label": "`List α` (finite sequence)", "patch": {"lean_name": "List"}},
        ],
    ),
    "continuous": (
        "Clarify continuity definition to target.",
        [
            {"id": "continuous", "label": "`Continuous f` (topological, Mathlib)", "patch": {"lean_name": "Continuous", "import": "Mathlib.Topology.Basic"}},
            {"id": "continuous_on", "label": "`ContinuousOn f s` (on a domain `s`)", "patch": {"lean_name": "ContinuousOn", "import": "Mathlib.Topology.Basic"}},
        ],
    ),
}


def _suggest_type_options(goal_text: str) -> list[GapOption]:
    opts: list[GapOption] = []
    if re.search(r"[+\-*]", goal_text):
        opts.extend(
            [
                GapOption("nat", "Natural numbers (`ℕ`)", {"type_expr": "Nat"}),
                GapOption("int", "Integers (`ℤ`)", {"type_expr": "Int"}),
                GapOption("real", "Real numbers (`ℝ`, requires Mathlib)", {"type_expr": "ℝ", "import": "Mathlib.Data.Real.Basic"}),
                GapOption(
                    "generic_add_comm",
                    "Generic type `[AddCommSemigroup α]`",
                    {"type_expr": "α", "typeclass": "[AddCommSemigroup α]"},
                ),
            ]
        )
    elif re.search(r"[<≤>≥]", goal_text):
        opts.extend(
            [
                GapOption("nat", "Natural numbers (`ℕ`)", {"type_expr": "Nat"}),
                GapOption("int", "Integers (`ℤ`)", {"type_expr": "Int"}),
                GapOption("real", "Real numbers (`ℝ`, requires Mathlib)", {"type_expr": "ℝ", "import": "Mathlib.Data.Real.Basic"}),
                GapOption(
                    "generic_order",
                    "Generic type `[LinearOrder α]`",
                    {"type_expr": "α", "typeclass": "[LinearOrder α]"},
                ),
            ]
        )
    else:
        opts.extend(
            [
                GapOption("nat", "Natural numbers (`ℕ`)", {"type_expr": "Nat"}),
                GapOption("int", "Integers (`ℤ`)", {"type_expr": "Int"}),
                GapOption("real", "Real numbers (`ℝ`, requires Mathlib)", {"type_expr": "ℝ", "import": "Mathlib.Data.Real.Basic"}),
                GapOption("prop", "Proposition (`Prop`)", {"type_expr": "Prop"}),
                GapOption("type", "Arbitrary type (`α : Type`)", {"type_expr": "α", "add_type_param": "α"}),
            ]
        )
    return opts


def _extract_denominator_hint(expr: str) -> str | None:
    """Best-effort denominator variable extractor for `a / b`."""
    m = re.search(r"/\s*\(?\s*([a-zA-Z_][a-zA-Z0-9_']*)", expr)
    return m.group(1) if m else None


def _has_matching_hypothesis(thm: DraftTheorem, patterns: tuple[str, ...]) -> bool:
    combined = " ".join(
        [h.raw_text + " " + (h.lean_expr or "") for h in thm.hypotheses]
        + thm.typeclasses
    ).lower()
    return any(re.search(pat, combined) for pat in patterns)


def _walk_steps(steps: list[DraftStep]) -> list[DraftStep]:
    out: list[DraftStep] = []
    for s in steps:
        out.append(s)
        out.extend(_walk_steps(s.children))
    return out


def detect_gaps(
    draft: DraftIR,
    existing_gaps: list[Gap] | None = None,
    env_resolver: Any | None = None,
    include_body_gaps: bool = True,
) -> list[Gap]:
    """Run all deterministic gap checks on `draft`, preserving resolved gaps.

    Parameters
    ----------
    draft:
        Current `DraftIR`.
    existing_gaps:
        Prior gaps from the session; resolved gaps are kept (matched by `dedup_key`)
        so users are not re-asked the same question after answering it.
    env_resolver:
        Optional Phase 3 `EnvResolver` used to populate `multiple_mathlib_matches`
        candidates for unresolved `definitions_referenced`.
    include_body_gaps:
        When False, unjustified proof-body steps are emitted with `severity='info'`
        so Phase 2 skeleton generation can proceed once header gaps are resolved.
    """
    preserved_by_key: dict[str, Gap] = {}
    extra_open_or_resolved: list[Gap] = []
    max_id_num = 0

    for g in existing_gaps or []:
        m = re.match(r"gap_(\d+)$", g.id)
        if m:
            max_id_num = max(max_id_num, int(m.group(1)))
        if g.dedup_key:
            preserved_by_key[g.dedup_key] = g
        elif g.origin == "verification" or g.category in ("semantic_verification_error", "header_change_request"):
            extra_open_or_resolved.append(g)

    next_num = max_id_num + 1
    out: list[Gap] = []
    seen_keys: set[str] = set()

    def register(gap: Gap) -> None:
        nonlocal next_num
        if gap.dedup_key in seen_keys:
            return
        seen_keys.add(gap.dedup_key)
        prev = preserved_by_key.get(gap.dedup_key)
        if prev is not None and prev.status == "resolved":
            out.append(prev)
            return
        if prev is not None:
            gap.id = prev.id
        else:
            gap.id = f"gap_{next_num}"
            next_num += 1
        out.append(gap)

    for thm in draft.theorems:
        thm.open_gap_ids = []
        goal_text = thm.goal_expr_lean or thm.goal_expr_raw

        if not thm.goal_expr_lean:
            register(
                Gap(
                    id="",
                    category="goal_translation",
                    severity="blocking",
                    status="open",
                    origin="deterministic_checker",
                    target_ref=f"{thm.id}.goal_expr_lean",
                    trigger_text=thm.goal_expr_raw,
                    question=(
                        f"Provide a Lean proposition for the explicit goal "
                        f"`{thm.goal_expr_raw}`."
                    ),
                    span=thm.span,
                    allow_free_text=True,
                    dedup_key=f"{thm.id}:goal_translation",
                )
            )

        # 1. Missing types — group untyped parameters AND unbound formula variables into one prompt.
        untyped = [p for p in thm.parameters if not p.type_expr]
        declared_names = {p.name for p in thm.parameters} | {h.name for h in thm.hypotheses}
        unbound_names: list[str] = []
        if goal_text and re.search(r"[=<>≤≥≠+\-*/]", goal_text):
            for v in UNBOUND_VAR_RE.findall(goal_text):
                if v in declared_names or v in unbound_names or v in UNBOUND_SKIP:
                    continue
                # Avoid treating single-letter `a` inside English words as a var when no operator is near.
                unbound_names.append(v)

        if untyped or unbound_names:
            missing_names = [p.name for p in untyped] + unbound_names
            names_str = ", ".join(missing_names)
            target_parts: list[str] = []
            if untyped:
                target_parts.append("params:" + ",".join(p.id for p in untyped))
            if unbound_names:
                target_parts.append("unbound:" + ",".join(unbound_names))
            register(
                Gap(
                    id="",
                    category="missing_type",
                    severity="blocking",
                    status="open",
                    origin="deterministic_checker",
                    target_ref=f"{thm.id}." + ";".join(target_parts),
                    trigger_text=goal_text or draft.source_text[:120],
                    question=(
                        f"Specify the type/domain for `{names_str}`."
                        + (
                            f" (Note: `{', '.join(unbound_names)}` appeared free in the statement without a binder.)"
                            if unbound_names
                            else ""
                        )
                    ),
                    span=untyped[0].span if untyped else thm.span,
                    options=_suggest_type_options(goal_text),
                    allow_free_text=True,
                    dedup_key=f"{thm.id}:missing_type:{','.join(sorted(missing_names))}",
                )
            )

        for hyp in thm.hypotheses:
            if hyp.lean_expr:
                continue
            register(
                Gap(
                    id="",
                    category="implicit_hypothesis",
                    severity="blocking",
                    status="open",
                    origin="deterministic_checker",
                    target_ref=f"{thm.id}.hypothesis:{hyp.id}",
                    trigger_text=hyp.raw_text,
                    question=(
                        f"Provide a Lean proposition for the explicit assumption "
                        f"`{hyp.raw_text}`."
                    ),
                    span=hyp.span,
                    allow_free_text=True,
                    dedup_key=f"{thm.id}:hypothesis_translation:{hyp.id}",
                )
            )

        # 2. Implicit hypotheses for partial/domain-sensitive operations.
        if DIVISION_RE.search(goal_text):
            denom = _extract_denominator_hint(goal_text) or "b"
            has_nonzero = _has_matching_hypothesis(
                thm,
                (
                    rf"\b{re.escape(denom)}\b\s*(?:≠|!=|>\s*0|<\s*0)",
                    r"ne\s+0|nonzero|non-zero|\bunits\b",
                    r"\[field\s+",
                ),
            )
            if not has_nonzero:
                register(
                    Gap(
                        id="",
                        category="implicit_hypothesis",
                        severity="blocking",
                        status="open",
                        origin="deterministic_checker",
                        target_ref=f"{thm.id}.hypotheses",
                        trigger_text=goal_text,
                        question=(
                            f"Expression involves division by `{denom}`. "
                            f"Confirm whether to add hypothesis `({denom} ≠ 0)`, restrict to a `Field`, "
                            f"or accept Lean's totalized division (`x / 0 = 0`)."
                        ),
                        span=thm.span,
                        options=[
                            GapOption(
                                "add_ne_zero",
                                f"Add hypothesis `(h{denom} : {denom} ≠ 0)`",
                                {"add_hypothesis": f"{denom} ≠ 0", "hypothesis_name": f"h{denom}"},
                            ),
                            GapOption(
                                "add_pos",
                                f"Add hypothesis `(h{denom} : 0 < {denom})`",
                                {"add_hypothesis": f"0 < {denom}", "hypothesis_name": f"h{denom}"},
                            ),
                            GapOption(
                                "total_div",
                                "No extra hypothesis (use Lean's `x / 0 = 0` convention)",
                                {"accept_total_division": True},
                            ),
                        ],
                        allow_free_text=True,
                        dedup_key=f"{thm.id}:implicit_hyp:div:{denom}",
                    )
                )

        if SQRT_RE.search(goal_text) and not _has_matching_hypothesis(
            thm, (r"≥\s*0|>=\s*0|0\s*≤|0\s*<=|nonneg", r"\[nnreal\]|nnreal")
        ):
            register(
                Gap(
                    id="",
                    category="implicit_hypothesis",
                    severity="blocking",
                    status="open",
                    origin="deterministic_checker",
                    target_ref=f"{thm.id}.hypotheses",
                    trigger_text=goal_text,
                    question="Square root appears without a non-negativity hypothesis. Add `x ≥ 0` or accept Lean's totalized `Real.sqrt` (`sqrt x = 0` for `x ≤ 0`)?",
                    span=thm.span,
                    options=[
                        GapOption("nonneg", "Add non-negativity hypothesis (e.g., `0 ≤ x`)", {"add_hypothesis": "0 ≤ x"}),
                        GapOption("total_sqrt", "No extra hypothesis (totalized `Real.sqrt`)", {"accept_total_sqrt": True}),
                    ],
                    allow_free_text=True,
                    dedup_key=f"{thm.id}:implicit_hyp:sqrt",
                )
            )

        if LOG_RE.search(goal_text) and not _has_matching_hypothesis(
            thm, (r">\s*0|0\s*<|pos\b|≠\s*0|!=\s*0", r"posreal")
        ):
            register(
                Gap(
                    id="",
                    category="implicit_hypothesis",
                    severity="blocking",
                    status="open",
                    origin="deterministic_checker",
                    target_ref=f"{thm.id}.hypotheses",
                    trigger_text=goal_text,
                    question="Logarithm appears without a positivity/nonzero hypothesis. Confirm the required domain condition.",
                    span=thm.span,
                    options=[
                        GapOption("pos", "Add positivity hypothesis (e.g., `0 < x`)", {"add_hypothesis": "0 < x"}),
                        GapOption("nonzero", "Add nonzero hypothesis (e.g., `x ≠ 0`)", {"add_hypothesis": "x ≠ 0"}),
                        GapOption("total_log", "No extra hypothesis (use totalized `Real.log`)", {"accept_total_log": True}),
                    ],
                    allow_free_text=True,
                    dedup_key=f"{thm.id}:implicit_hyp:log",
                )
            )

        # Truncating subtraction check when variables are typed as Nat.
        nat_params = [p.name for p in thm.parameters if p.type_expr in ("Nat", "ℕ")]
        if SUB_RE.search(goal_text) and nat_params:
            has_sub_guard = _has_matching_hypothesis(thm, (r"≤|<=|≥|>=|<|>", r"nat\.sub|trunc"))
            if not has_sub_guard:
                register(
                    Gap(
                        id="",
                        category="implicit_hypothesis",
                        severity="blocking",
                        status="open",
                        origin="deterministic_checker",
                        target_ref=f"{thm.id}.hypotheses",
                        trigger_text=goal_text,
                        question="Subtraction appears over `ℕ` (where `a - b = 0` if `a < b`). Confirm whether to keep truncating `Nat.sub`, add an ordering hypothesis (e.g., `b ≤ a`), or switch to `ℤ`.",
                        span=thm.span,
                        options=[
                            GapOption("nat_sub", "Keep truncating `Nat.sub`", {"accept_nat_sub": True}),
                            GapOption("add_le", "Add hypothesis `b ≤ a`", {"add_hypothesis": "b ≤ a"}),
                            GapOption("switch_int", "Change variables to `ℤ`", {"override_type": "Int"}),
                        ],
                        allow_free_text=True,
                        dedup_key=f"{thm.id}:implicit_hyp:nat_sub",
                    )
                )

        # 3. Ambiguous definitions & 4. Multiple Mathlib matches.
        for dref in thm.definitions_referenced:
            if dref.resolved_lean_name:
                continue
            phrase_key = dref.phrase.lower().strip()

            # Let Phase 3 env_resolver populate candidates when available.
            if env_resolver is not None and not dref.candidates:
                res = env_resolver.resolve_phrase(dref.phrase)
                dref.candidates = res.get("candidates", [])
                if res.get("status") == "resolved" and res.get("best_name"):
                    dref.resolved_lean_name = res["best_name"]
                    dref.status = "resolved"
                    continue
                if res.get("status") == "ambiguous":
                    dref.status = "ambiguous"

            if dref.status == "ambiguous" or len(dref.candidates) > 1:
                opts = [
                    GapOption(
                        id=f"cand_{i}",
                        label=f"`{c.get('name')}` — {c.get('signature', '')[:80]}",
                        patch={
                            "target_ref_id": dref.id,
                            "lean_name": c.get("name"),
                            "import": c.get("module"),
                        },
                    )
                    for i, c in enumerate(dref.candidates[:5], start=1)
                ]
                register(
                    Gap(
                        id="",
                        category="multiple_mathlib_matches",
                        severity="blocking",
                        status="open",
                        origin="env_resolver",
                        target_ref=f"{thm.id}.{dref.id}",
                        trigger_text=dref.phrase,
                        question=f"Multiple candidate definitions matched `{dref.phrase}`. Which one should be used?",
                        span=dref.span,
                        options=opts,
                        allow_free_text=True,
                        dedup_key=f"{thm.id}:mathlib_match:{phrase_key}",
                    )
                )
            elif phrase_key in AMBIGUOUS_PHRASES:
                q_text, raw_opts = AMBIGUOUS_PHRASES[phrase_key]
                opts = [
                    GapOption(
                        id=o["id"],
                        label=o["label"],
                        patch={**o["patch"], "target_ref_id": dref.id},
                    )
                    for o in raw_opts
                ]
                register(
                    Gap(
                        id="",
                        category="ambiguous_definition",
                        severity="blocking",
                        status="open",
                        origin="deterministic_checker",
                        target_ref=f"{thm.id}.{dref.id}",
                        trigger_text=dref.phrase,
                        question=q_text,
                        span=dref.span,
                        options=opts,
                        allow_free_text=True,
                        dedup_key=f"{thm.id}:ambiguous_def:{phrase_key}",
                    )
                )

        # 5. Unjustified / hand-waved proof steps.
        for step in _walk_steps(thm.steps):
            if step.justification_status in ("user_sorry", "user_axiom", "justified"):
                continue
            low_step = step.human_text.lower()
            is_handwave = any(cue in low_step for cue in HANDWAVE_CUES)
            if step.justification_status == "unjustified" or is_handwave:
                severity = "blocking" if include_body_gaps else "info"
                register(
                    Gap(
                        id="",
                        category="unjustified_step",
                        severity=severity,
                        status="open",
                        origin="deterministic_checker",
                        target_ref=step.id,
                        trigger_text=step.human_text,
                        question=(
                            f"Step `{step.id}` ({step.human_text!r}) lacks a formal justification. "
                            "How would you like to handle it?"
                        ),
                        span=step.span,
                        options=[
                            GapOption(
                                "supply_lemma",
                                "Supply a lemma or proof hint",
                                {"resolution_kind": "supply_lemma", "target_step_id": step.id},
                            ),
                            GapOption(
                                "mark_sorry",
                                "Leave as explicit `sorry` placeholder (flagged in output)",
                                {"resolution_kind": "allow_sorry", "target_step_id": step.id},
                            ),
                            GapOption(
                                "add_axiom",
                                "Introduce as an explicit user-approved `axiom` (flagged in output)",
                                {"resolution_kind": "add_axiom", "target_step_id": step.id},
                            ),
                        ],
                        allow_free_text=True,
                        dedup_key=f"{thm.id}:unjustified:{step.id}",
                    )
                )

        # 6. Well-formedness: reject unresolved placeholder markers in Lean goal expression.
        if thm.goal_expr_lean and PLACEHOLDER_RE.search(thm.goal_expr_lean):
            register(
                Gap(
                    id="",
                    category="ambiguous_definition",
                    severity="blocking",
                    status="open",
                    origin="deterministic_checker",
                    target_ref=f"{thm.id}.goal_expr_lean",
                    trigger_text=thm.goal_expr_lean,
                    question="Goal expression contains an unresolved placeholder. Provide the exact intended statement.",
                    span=thm.span,
                    allow_free_text=True,
                    dedup_key=f"{thm.id}:placeholder_goal",
                )
            )

    out.extend(
        gap
        for key, gap in preserved_by_key.items()
        if gap.status == "resolved" and key not in seen_keys
    )

    # Preserve verification-originated / header-change gaps.
    out.extend(extra_open_or_resolved)

    # Update open_gap_ids per theorem.
    for thm in draft.theorems:
        thm.open_gap_ids = [
            g.id
            for g in out
            if g.status == "open"
            and g.severity == "blocking"
            and (g.target_ref.startswith(thm.id) or g.dedup_key.startswith(f"{thm.id}:"))
        ]
    return out


def can_synthesize(gaps: list[Gap]) -> tuple[bool, list[Gap]]:
    """Synthesis gatekeeper: returns `(allowed, blocking_open_gaps)`."""
    blocking = [g for g in gaps if g.status == "open" and g.severity == "blocking"]
    return (len(blocking) == 0, blocking)
