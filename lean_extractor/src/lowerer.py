"""Deterministically lower a nested Proof IR JSON into a literal English outline."""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


DEFAULT_OUT_DIR = Path("output/lowered")

# Match the leading tactic keyword (ignoring leading bullet/focus markers).
HEAD_TACTIC_RE = re.compile(r"^(?:[·•]\s*|\|\s*)*([a-zA-Z_][a-zA-Z0-9_']*)\b(.*)$", re.DOTALL)


@dataclass
class LoweredStep:
    id: str
    ir_step_id: str
    span: dict[str, int]
    tactic_head: str
    tactic_raw: str
    text: str
    goals_before: list[str]
    goals_after: list[str]
    has_sorry: bool
    children: list[LoweredStep] = field(default_factory=list)


@dataclass
class LoweredTheorem:
    id: str
    name: str
    statement: str
    dependencies: list[str]
    axioms_used: list[str]
    has_sorry: bool
    has_custom_axioms: bool
    warnings: list[str]
    steps: list[LoweredStep] = field(default_factory=list)


@dataclass
class LoweredProof:
    file: str
    theorems: list[LoweredTheorem]
    unassigned_steps: list[LoweredStep]
    has_errors: bool
    has_sorry: bool


def _compact(text: str, max_len: int = 80) -> str:
    """Collapse newlines/spaces for single-line literal step descriptions."""
    collapsed = " ".join(text.split())
    if len(collapsed) <= max_len:
        return collapsed
    return collapsed[: max_len - 3].rstrip() + "..."


def _strip_by_prefix(tactic: str) -> str:
    t = tactic.strip()
    if t.startswith("by "):
        return t[3:].strip()
    return t


def _goal_delta(before: list[str], after: list[str]) -> str:
    if not after and before:
        return "This closes the current goal."
    if len(after) > len(before):
        return f"This splits the goal into {len(after)} subgoals."
    if len(after) < len(before):
        return f"This reduces the remaining obligations from {len(before)} to {len(after)}."
    return ""


def _lower_tactic_text(tactic_raw: str, goals_before: list[str], goals_after: list[str], has_sorry: bool) -> tuple[str, str]:
    """Return (tactic_head, literal_english_text) for a single tactic string."""
    cleaned = _strip_by_prefix(tactic_raw)
    if has_sorry:
        return ("sorry", f"[OPEN OBLIGATION: proof step left unfinished via `{_compact(cleaned)}`.]")

    match = HEAD_TACTIC_RE.match(cleaned)
    if not match:
        delta = _goal_delta(goals_before, goals_after)
        base = f"Apply `{_compact(cleaned)}`."
        return ("unknown", f"{base} {delta}".strip())

    head = match.group(1)
    rest = _compact(match.group(2).strip(), max_len=100)
    delta = _goal_delta(goals_before, goals_after)

    # Rule-based lowering templates by tactic family.
    if head in {"intro", "intros"}:
        text = f"Assume/introduce {rest}." if rest else "Introduce the next hypothesis or variable."
    elif head == "rintro":
        text = f"Introduce and destructure {rest}." if rest else "Introduce and destructure the hypothesis."
    elif head in {"obtain", "rcases"}:
        text = f"Unpack an existing assumption using `{head} {rest}`."
    elif head in {"rw", "rewrite"}:
        text = f"Rewrite the goal using {rest}."
    elif head in {"simp", "dsimp"}:
        if rest:
            text = f"Simplify using {rest}."
        else:
            text = "Simplify the expression using standard simplification rules."
    elif head == "ring":
        text = "Conclude by ring-algebraic normalization."
    elif head in {"linarith", "nlinarith"}:
        text = "Conclude by linear arithmetic."
    elif head == "omega":
        text = "Conclude by integer/natural-number linear arithmetic."
    elif head == "norm_num":
        text = "Conclude by numerical evaluation."
    elif head == "decide":
        text = "Conclude by decidable computation."
    elif head == "induction":
        target = rest.split(" with", 1)[0].strip()
        text = f"Proceed by induction on {target}." if target else "Proceed by induction."
    elif head == "cases":
        target = rest.split(" with", 1)[0].strip()
        text = f"Proceed by case analysis on {target}." if target else "Proceed by case analysis."
    elif head == "by_cases":
        text = f"Split into cases depending on whether {rest} holds."
    elif head == "constructor":
        text = "Split the goal into its constituent subgoals."
    elif head == "split":
        text = "Split on the conditional/match expression in the goal."
    elif head in {"left", "right"}:
        text = f"Choose the {head} branch of the disjunction."
    elif head in {"use", "exists"}:
        text = f"Provide witness {rest}."
    elif head == "exact":
        text = f"Close the goal directly with `{rest}`."
    elif head == "apply":
        text = f"Apply `{rest}` to reduce the goal."
    elif head == "refine":
        text = f"Reduce the goal using the partial term `{rest}`."
    elif head == "have":
        text = f"Claim the intermediate fact `{rest}`."
    elif head == "let":
        text = f"Define locally `{rest}`."
    elif head == "calc":
        text = "Prove the relation via a chain of equalities/inequalities."
    elif head == "rfl":
        text = "This holds by reflexivity."
    elif head == "assumption":
        text = "This follows directly from the assumptions."
    elif head == "trivial":
        text = "This follows trivially."
    elif head == "contradiction":
        text = "This yields a contradiction with the assumptions."
    elif head == "exfalso":
        text = "It suffices to derive a contradiction."
    elif head == "by":
        text = "Enter tactic proof mode."
    else:
        # Safe fallback: never silently skip or guess an unrecognized tactic.
        text = f"Execute tactic `{head}` (`{_compact(cleaned)}`)."

    if delta and head not in {"rfl", "assumption", "trivial", "contradiction", "exact"}:
        text = f"{text} {delta}"

    return (head, text)


def _lower_step(step: dict[str, Any]) -> LoweredStep:
    goals_before = [str(g) for g in step.get("goals_before", [])]
    goals_after = [str(g) for g in step.get("goals_after", [])]
    tactic_raw = str(step.get("tactic", "")).strip()
    has_sorry = bool(step.get("has_sorry", False))
    head, text = _lower_tactic_text(tactic_raw, goals_before, goals_after, has_sorry)

    children = [_lower_step(child) for child in step.get("children", [])]
    step_id = str(step.get("id", ""))

    return LoweredStep(
        id=f"low.{step_id}",
        ir_step_id=step_id,
        span=dict(step.get("span", {})),
        tactic_head=head,
        tactic_raw=tactic_raw,
        text=text,
        goals_before=goals_before,
        goals_after=goals_after,
        has_sorry=has_sorry,
        children=children,
    )


def lower_proof_ir(ir: dict[str, Any]) -> LoweredProof:
    """Lower a Proof IR dict into a deterministic LoweredProof."""
    theorems: list[LoweredTheorem] = []

    for thm in ir.get("theorems", []):
        axioms = [str(a) for a in thm.get("axioms_used", [])]
        has_sorry = bool(thm.get("has_sorry", False))
        has_custom_axioms = bool(thm.get("has_custom_axioms", False))

        warnings: list[str] = []
        if has_sorry:
            warnings.append("Contains `sorry` / `admit` (incomplete proof).")
        if has_custom_axioms:
            standard = {"propext", "Classical.choice", "Quot.sound", "sorryAx"}
            custom = [a for a in axioms if a not in standard]
            warnings.append(f"Depends on non-standard axiom(s): {', '.join(custom)}.")

        theorems.append(
            LoweredTheorem(
                id=str(thm.get("id", "")),
                name=str(thm.get("name", "")),
                statement=str(thm.get("type", "")),
                dependencies=[str(dep) for dep in thm.get("dependencies", [])],
                axioms_used=axioms,
                has_sorry=has_sorry,
                has_custom_axioms=has_custom_axioms,
                warnings=warnings,
                steps=[_lower_step(s) for s in thm.get("steps", [])],
            )
        )

    unassigned = [_lower_step(s) for s in ir.get("unassigned_steps", [])]

    return LoweredProof(
        file=str(ir.get("file", "")),
        theorems=theorems,
        unassigned_steps=unassigned,
        has_errors=bool(ir.get("has_errors", False)),
        has_sorry=bool(ir.get("has_sorry", False)),
    )


def render_markdown(lowered: LoweredProof) -> str:
    """Render a LoweredProof as a quick human-inspectable Markdown outline."""
    lines: list[str] = [f"# Lowered Proof Outline: `{lowered.file}`", ""]

    if lowered.has_errors:
        lines.append("> **Warning:** Source Lean file had elaboration errors.")
        lines.append("")

    def emit_steps(steps: list[LoweredStep], indent: int = 0) -> None:
        pad = "  " * indent
        for s in steps:
            sp = s.span
            loc = f"L{sp.get('start_line', '?')}:C{sp.get('start_col', '?')}"
            lines.append(f"{pad}- **[{s.ir_step_id} @ {loc}]** {s.text}")
            emit_steps(s.children, indent + 1)

    for thm in lowered.theorems:
        lines.append(f"## Theorem `{thm.name}` (`{thm.id}`)")
        lines.append(f"**Statement:** `{thm.statement}`")
        for w in thm.warnings:
            lines.append(f"- **WARNING:** {w}")
        lines.append("")
        if thm.steps:
            emit_steps(thm.steps)
        else:
            lines.append("_No tactic steps recorded (may be a term-mode proof or unassigned)._")
        lines.append("")

    if lowered.unassigned_steps:
        lines.append("## Unassigned Steps")
        emit_steps(lowered.unassigned_steps)
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Deterministically lower Proof IR JSON into a literal English outline."
    )
    parser.add_argument(
        "input",
        nargs="?",
        help="Path to Proof IR JSON file (defaults to stdin).",
    )
    parser.add_argument(
        "-d",
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help=f"Directory for lowered output files (default: {DEFAULT_OUT_DIR}).",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Optional explicit output file path (overrides --out-dir).",
    )
    parser.add_argument(
        "--format",
        choices=("json", "md"),
        default="json",
        help="Output format: json (for style/refiner stage) or md (preview outline).",
    )
    args = parser.parse_args()

    if args.input:
        raw_text = Path(args.input).read_text(encoding="utf-8")
    else:
        raw_text = sys.stdin.read()

    ir_data = json.loads(raw_text)
    lowered = lower_proof_ir(ir_data)

    if args.format == "md":
        content = render_markdown(lowered)
        suffix = ".lowered.md"
    else:
        content = json.dumps(asdict(lowered), indent=2, ensure_ascii=False) + "\n"
        suffix = ".lowered.json"

    if args.output:
        out_path = args.output
    else:
        lean_file = ir_data.get("file") or args.input or "proof"
        stem = Path(lean_file).stem
        out_path = args.out_dir / f"{stem}{suffix}"

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(content, encoding="utf-8")
    print(f"Wrote lowered proof to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())