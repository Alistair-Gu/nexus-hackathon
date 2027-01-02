"""Deterministic fidelity validator for Phase 1 refined proofs."""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


DEFAULT_OUT_DIR = Path("output/validation")

STANDARD_AXIOMS = {"propext", "Classical.choice", "Quot.sound", "sorryAx"}

# Matches explicit IR node references such as [thm_1.s1] or [thm_1.s2.1].
IR_REF_RE = re.compile(r"\b((?:thm_\d+|unassigned)\.s\d+(?:\.\d+)*)\b")

# Lightweight binder extractor for Lean theorem types, e.g. "(n : Nat) (h : n > 0)".
BINDER_RE = re.compile(r"\(([^():]+):\s*[^()]*\)")

# Quantifier/connective markers in Lean statements vs. acceptable English/symbol cues.
QUANTIFIER_CHECKS: list[tuple[str, str, tuple[str, ...]]] = [
    ("forall", r"∀|\bforall\b", ("∀", "for all", "for every", "given any", "let ", "fix ")),
    ("exists", r"∃|\bexists\b", ("∃", "there exists", "some ", "for some", "witness")),
    ("not_equal", r"≠", ("≠", "!=", "not equal", "distinct", "nonzero", "non-zero")),
    ("negation", r"¬", ("¬", "not ", "false", "contradiction", "cannot", "never")),
]

SORRY_CUES = ("sorry", "admit", "open obligation", "incomplete", "unfinished", "placeholder")

# Strong tactic-family prose claims -> tactic heads that must exist in that theorem's IR.
TACTIC_CLAIM_CHECKS: list[tuple[str, tuple[str, ...], tuple[str, ...]]] = [
    ("induction", ("by induction", "proceed by induction", "mathematical induction"), ("induction",)),
    ("reflexivity", ("by reflexivity", "holds by reflexivity"), ("rfl", "refl", "calc")),
    ("contradiction", ("by contradiction", "yields a contradiction", "gives a contradiction"), ("contradiction", "exfalso", "absurd")),
]


@dataclass
class Violation:
    code: str
    severity: str  # "error" | "warning"
    theorem_id: str | None
    message: str
    ir_refs: list[str] = field(default_factory=list)


@dataclass
class ValidationReport:
    file: str
    passed: bool
    error_count: int
    warning_count: int
    referenced_ids: list[str]
    known_step_ids: list[str]
    violations: list[Violation] = field(default_factory=list)


def _collect_steps(steps: list[dict[str, Any]], out: dict[str, dict[str, Any]]) -> None:
    """Recursively index steps by their IR step ID."""
    for step in steps:
        sid = str(step.get("ir_step_id") or step.get("id") or "")
        if sid:
            out[sid] = step
        _collect_steps(step.get("children", []), out)


def _extract_binder_names(statement: str) -> list[str]:
    names: list[str] = []
    for group in BINDER_RE.findall(statement):
        for token in group.split():
            if token and token.isidentifier() and token not in names:
                names.append(token)
    return names


def _flatten_refined_output(refined: dict[str, Any] | str) -> tuple[str, set[str], dict[str, str]]:
    """Return (full_text, all_ir_refs, text_by_theorem_id)."""
    if isinstance(refined, str):
        refs = set(IR_REF_RE.findall(refined))
        return refined, refs, {}

    chunks: list[str] = []
    refs: set[str] = set()
    by_thm: dict[str, str] = {}

    for thm in refined.get("theorems", []):
        thm_id = str(thm.get("id", ""))
        thm_parts: list[str] = []
        for field_name in ("header", "summary", "text", "warnings"):
            val = thm.get(field_name)
            if isinstance(val, str):
                thm_parts.append(val)
                refs.update(IR_REF_RE.findall(val))
            elif isinstance(val, list):
                for item in val:
                    s = str(item)
                    thm_parts.append(s)
                    refs.update(IR_REF_RE.findall(s))

        for block in thm.get("blocks", []):
            if isinstance(block, dict):
                txt = str(block.get("text", ""))
                thm_parts.append(txt)
                refs.update(IR_REF_RE.findall(txt))
                for ref in block.get("ir_refs", []):
                    refs.add(str(ref))
            else:
                s = str(block)
                thm_parts.append(s)
                refs.update(IR_REF_RE.findall(s))

        joined = "\n".join(thm_parts)
        chunks.append(joined)
        if thm_id:
            by_thm[thm_id] = joined

    # Support top-level plain `text` / `markdown` keys too.
    for key in ("text", "markdown"):
        if isinstance(refined.get(key), str):
            txt = refined[key]
            chunks.append(txt)
            refs.update(IR_REF_RE.findall(txt))

    return "\n".join(chunks), refs, by_thm


def validate_output(
    source_ir: dict[str, Any],
    refined: dict[str, Any] | str,
    mode: str = "standard",
) -> ValidationReport:
    """Validate a refined proof output against a Proof IR or LoweredProof dict."""
    violations: list[Violation] = []
    known_steps: dict[str, dict[str, Any]] = {}
    thm_steps: dict[str, dict[str, dict[str, Any]]] = {}

    for thm in source_ir.get("theorems", []):
        thm_id = str(thm.get("id", ""))
        local: dict[str, dict[str, Any]] = {}
        _collect_steps(thm.get("steps", []), local)
        thm_steps[thm_id] = local
        known_steps.update(local)

    _collect_steps(source_ir.get("unassigned_steps", []), known_steps)

    full_text, cited_refs, text_by_thm = _flatten_refined_output(refined)
    full_lower = full_text.lower()

    # 1. Traceability: reject any cited IR node ID that does not exist in the source IR.
    unknown_refs = sorted(ref for ref in cited_refs if ref not in known_steps)
    if unknown_refs:
        violations.append(
            Violation(
                code="unknown_ir_ref",
                severity="error",
                theorem_id=None,
                message=f"Output cites non-existent IR step ID(s): {', '.join(unknown_refs)}.",
                ir_refs=unknown_refs,
            )
        )

    # 2. Require at least some IR citations whenever the IR has tactic steps.
    if known_steps and not cited_refs:
        violations.append(
            Violation(
                code="missing_traceability",
                severity="error",
                theorem_id=None,
                message="Output contains no IR step ID references despite tactic steps in the IR.",
            )
        )

    # 3. Per-theorem fidelity checks: sorry, custom axioms, binders, quantifiers.
    for thm in source_ir.get("theorems", []):
        thm_id = str(thm.get("id", ""))
        thm_name = str(thm.get("name", thm_id))
        statement = str(thm.get("statement") or thm.get("type") or "")
        thm_text = text_by_thm.get(thm_id, full_text)
        thm_lower = thm_text.lower()
        local_steps = thm_steps.get(thm_id, {})

        # 3a. Never hide `sorry` / `admit`.
        sorry_steps = [sid for sid, st in local_steps.items() if st.get("has_sorry")]
        if thm.get("has_sorry") or sorry_steps:
            if not any(cue in thm_lower for cue in SORRY_CUES):
                violations.append(
                    Violation(
                        code="hidden_sorry",
                        severity="error",
                        theorem_id=thm_id,
                        message=f"Theorem `{thm_name}` uses `sorry`/`admit`, but refined output does not disclose it.",
                        ir_refs=sorry_steps,
                    )
                )
            missing_sorry_refs = [sid for sid in sorry_steps if sid not in cited_refs]
            if missing_sorry_refs:
                violations.append(
                    Violation(
                        code="uncited_sorry_step",
                        severity="error",
                        theorem_id=thm_id,
                        message=f"Theorem `{thm_name}` omits citation(s) to unfinished IR step(s): {', '.join(missing_sorry_refs)}.",
                        ir_refs=missing_sorry_refs,
                    )
                )

        # 3b. Never hide non-standard axioms.
        axioms = [str(a) for a in thm.get("axioms_used", [])]
        custom_axioms = [a for a in axioms if a not in STANDARD_AXIOMS]
        for ax in custom_axioms:
            if ax.lower() not in thm_lower:
                violations.append(
                    Violation(
                        code="hidden_custom_axiom",
                        severity="error",
                        theorem_id=thm_id,
                        message=f"Theorem `{thm_name}` depends on custom axiom `{ax}`, which is missing from the output.",
                    )
                )

        # 3c. Named binder preservation (error in standard/annotated, warning in concise).
        if statement:
            binder_names = _extract_binder_names(statement)
            missing_binders = [
                b for b in binder_names
                if not re.search(rf"\b{re.escape(b)}\b", thm_text)
            ]
            if missing_binders:
                violations.append(
                    Violation(
                        code="dropped_binder",
                        severity="warning" if mode == "concise" else "error",
                        theorem_id=thm_id,
                        message=f"Theorem `{thm_name}` may have dropped parameter/hypothesis name(s): {', '.join(missing_binders)}.",
                    )
                )

            # 3d. Quantifier / negation preservation check (warning-level heuristic).
            for q_name, pattern, cues in QUANTIFIER_CHECKS:
                if re.search(pattern, statement) and not any(c in thm_lower for c in cues):
                    violations.append(
                        Violation(
                            code=f"missing_quantifier_{q_name}",
                            severity="warning",
                            theorem_id=thm_id,
                            message=f"Theorem `{thm_name}` statement contains `{q_name}` marker, but no matching cue was found in prose.",
                        )
                    )

        # 3e. Reject omitted theorems (e.g., term-mode theorems dropped by LLM).
        if isinstance(refined, dict) and refined.get("theorems") is not None and thm_id and thm_id not in text_by_thm:
            violations.append(
                Violation(
                    code="missing_theorem",
                    severity="error",
                    theorem_id=thm_id,
                    message=f"Theorem `{thm_name}` (`{thm_id}`) is present in the IR but missing from the refined output.",
                )
            )

        # A theorem without tactic steps still needs an explanation block; a header alone is not a human proof.
        if isinstance(refined, dict) and not local_steps:
            refined_thm = next(
                (
                    item
                    for item in refined.get("theorems", [])
                    if isinstance(item, dict) and str(item.get("id", "")) == thm_id
                ),
                None,
            )
            has_explanation = refined_thm and any(
                isinstance(block, dict) and str(block.get("text", "")).strip()
                for block in refined_thm.get("blocks", [])
            )
            if not has_explanation:
                violations.append(
                    Violation(
                        code="missing_term_mode_explanation",
                        severity="error",
                        theorem_id=thm_id,
                        message=f"Theorem `{thm_name}` has no tactic steps and needs a non-empty term-mode explanation block.",
                    )
                )

        # 3f. Reject hallucinated strong tactic claims not backed by IR tactic heads.
        if thm_id in text_by_thm:
            ir_heads = {
                str(st.get("tactic_head") or str(st.get("tactic", "")).split(" ", 1)[0]).strip().lower()
                for st in local_steps.values()
            }
            for claim_name, prose_cues, allowed_heads in TACTIC_CLAIM_CHECKS:
                if any(cue in thm_lower for cue in prose_cues) and not (ir_heads & set(allowed_heads)):
                    violations.append(
                        Violation(
                            code="hallucinated_tactic",
                            severity="error",
                            theorem_id=thm_id,
                            message=(
                                f"Theorem `{thm_name}` prose claims `{claim_name}`, "
                                f"but no matching tactic ({', '.join(allowed_heads)}) exists in its IR steps."
                            ),
                        )
                    )

    # 4. In standard/annotated mode, warn if any non-trivial step ID is uncovered.
    if mode in ("standard", "annotated"):
        uncovered = sorted(sid for sid in known_steps if sid not in cited_refs)
        if uncovered:
            violations.append(
                Violation(
                    code="uncovered_steps",
                    severity="warning",
                    theorem_id=None,
                    message=f"Some IR steps were not cited in `{mode}` mode: {', '.join(uncovered)}.",
                    ir_refs=uncovered,
                )
            )

    # 5. Global sorry guard for unassigned steps.
    unassigned_sorry = [
        sid for sid, st in known_steps.items()
        if sid.startswith("unassigned.") and st.get("has_sorry")
    ]
    if unassigned_sorry and not any(cue in full_lower for cue in SORRY_CUES):
        violations.append(
            Violation(
                code="hidden_unassigned_sorry",
                severity="error",
                theorem_id=None,
                message="Unassigned steps contain `sorry`/`admit`, but refined output does not disclose it.",
                ir_refs=unassigned_sorry,
            )
        )

    errors = sum(1 for v in violations if v.severity == "error")
    warnings = sum(1 for v in violations if v.severity == "warning")

    return ValidationReport(
        file=str(source_ir.get("file", "")),
        passed=(errors == 0),
        error_count=errors,
        warning_count=warnings,
        referenced_ids=sorted(cited_refs),
        known_step_ids=sorted(known_steps),
        violations=violations,
    )


def format_violations_for_retry(report: ValidationReport) -> str:
    """Format validation errors so refiner.py can retry with targeted feedback."""
    lines = ["Your previous draft failed fidelity validation. Fix every error below:"]
    for v in report.violations:
        if v.severity == "error":
            lines.append(f"- [{v.code}] {v.message}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate a refined proof (.json or .md) against its Proof IR / LoweredProof JSON."
    )
    parser.add_argument(
        "source_ir",
        type=Path,
        help="Path to Proof IR (.ir.json) or LoweredProof (.lowered.json).",
    )
    parser.add_argument(
        "refined",
        type=Path,
        help="Path to refined output (.json or .md/.txt).",
    )
    parser.add_argument(
        "--mode",
        choices=("concise", "standard", "annotated"),
        default="standard",
        help="Detail mode used during refinement (default: standard).",
    )
    parser.add_argument(
        "-d",
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help=f"Directory for validation report JSON (default: {DEFAULT_OUT_DIR}).",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Optional explicit output path (overrides --out-dir).",
    )
    args = parser.parse_args()

    source_data = json.loads(args.source_ir.read_text(encoding="utf-8"))
    refined_text = args.refined.read_text(encoding="utf-8")
    if args.refined.suffix.lower() == ".json":
        refined_payload: dict[str, Any] | str = json.loads(refined_text)
    else:
        refined_payload = refined_text

    report = validate_output(source_data, refined_payload, mode=args.mode)

    if args.output:
        out_path = args.output
    else:
        stem = Path(source_data.get("file") or args.source_ir).stem
        out_path = args.out_dir / f"{stem}.validation.json"

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(asdict(report), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    status = "PASS" if report.passed else "FAIL"
    print(
        f"[{status}] {report.error_count} error(s), {report.warning_count} warning(s) "
        f"-> {out_path}"
    )
    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())