"""Build a nested, traceable Proof IR from Extract.lean JSON output."""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


SORRY_TOKEN_RE = re.compile(r"\b(sorry|admit)\b")


@dataclass(frozen=True, order=True)
class Span:
    start_line: int
    start_col: int
    end_line: int
    end_col: int

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Span:
        return cls(
            start_line=int(data["start_line"]),
            start_col=int(data["start_col"]),
            end_line=int(data["end_line"]),
            end_col=int(data["end_col"]),
        )

    @property
    def start(self) -> tuple[int, int]:
        return (self.start_line, self.start_col)

    @property
    def end(self) -> tuple[int, int]:
        return (self.end_line, self.end_col)

    def contains(self, other: Span) -> bool:
        """True if self's range completely encloses other's range."""
        return self.start <= other.start and other.end <= self.end

    def strictly_contains(self, other: Span) -> bool:
        return self.contains(other) and self != other

    def is_zero_width(self) -> bool:
        return self.start == self.end


@dataclass
class ProofStep:
    id: str
    kind: str
    tactic: str
    span: Span
    goals_before: list[str]
    goals_after: list[str]
    has_sorry: bool = False
    children: list[ProofStep] = field(default_factory=list)


@dataclass
class HypothesisIR:
    name: str
    type: str
    binder_info: str = "explicit"


@dataclass
class TheoremIR:
    id: str
    name: str
    type: str
    span: Span | None
    axioms_used: list[str]
    has_sorry: bool
    has_custom_axioms: bool
    hypotheses: list[HypothesisIR] = field(default_factory=list)
    conclusion: str = ""
    dependencies: list[str] = field(default_factory=list)
    steps: list[ProofStep] = field(default_factory=list)


@dataclass
class DiagnosticIR:
    severity: str
    line: int
    col: int
    message: str


@dataclass
class ProofIR:
    file: str
    theorems: list[TheoremIR]
    unassigned_steps: list[ProofStep]
    diagnostics: list[DiagnosticIR]
    has_errors: bool
    has_sorry: bool


def _is_noop_step(step: dict[str, Any]) -> bool:
    """Drop InfoTree noise where tactic text is empty or goals never changed."""
    tactic = str(step.get("tactic", "")).strip()
    if not tactic:
        return True
    before = step.get("goals_before", [])
    after = step.get("goals_after", [])
    return before == after and not SORRY_TOKEN_RE.search(tactic)


def _deduplicate_steps(raw_steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collapse duplicate TacticInfo nodes sharing the exact same span.

    Lean often emits multiple InfoTree nodes for the same source range
    (e.g., macro expansion + elaborated tactic). Keep the entry with the
    most informative goal delta, breaking ties by longer tactic text.
    """
    best_by_span: dict[Span, dict[str, Any]] = {}

    for step in raw_steps:
        if "span" not in step or _is_noop_step(step):
            continue
        span = Span.from_dict(step["span"])
        if span.is_zero_width():
            continue

        existing = best_by_span.get(span)
        if existing is None:
            best_by_span[span] = step
            continue

        new_score = (
            len(step.get("goals_before", [])) + len(step.get("goals_after", [])),
            len(str(step.get("tactic", ""))),
        )
        old_score = (
            len(existing.get("goals_before", []))
            + len(existing.get("goals_after", [])),
            len(str(existing.get("tactic", ""))),
        )
        if new_score > old_score:
            best_by_span[span] = step

    # Sort outermost-first: earliest start, then latest end.
    return sorted(
        best_by_span.values(),
        key=lambda s: (
            s["span"]["start_line"],
            s["span"]["start_col"],
            -s["span"]["end_line"],
            -s["span"]["end_col"],
        ),
    )


def _assign_ids(steps: list[ProofStep], prefix: str) -> None:
    """Assign hierarchical, deterministic IDs (e.g., thm_1.s1, thm_1.s1.1)."""
    for idx, step in enumerate(steps, start=1):
        step.id = f"{prefix}.{idx}" if prefix.endswith("s") is False and "." in prefix else f"{prefix}{idx}"
        if step.children:
            _assign_ids(step.children, f"{step.id}.")


def _build_step_tree(raw_steps: list[dict[str, Any]], id_prefix: str) -> list[ProofStep]:
    """Nest tactic steps strictly by source-span containment."""
    deduped = _deduplicate_steps(raw_steps)
    roots: list[ProofStep] = []
    stack: list[ProofStep] = []

    for raw in deduped:
        span = Span.from_dict(raw["span"])
        tactic = str(raw.get("tactic", "")).strip()
        node = ProofStep(
            id="",
            kind=str(raw.get("kind", "tactic")),
            tactic=tactic,
            span=span,
            goals_before=[str(g) for g in raw.get("goals_before", [])],
            goals_after=[str(g) for g in raw.get("goals_after", [])],
            has_sorry=bool(SORRY_TOKEN_RE.search(tactic)),
        )

        # Pop ancestors that do not strictly enclose this step's span.
        while stack and not stack[-1].span.strictly_contains(node.span):
            stack.pop()

        if stack:
            stack[-1].children.append(node)
        else:
            roots.append(node)
        stack.append(node)

    # Assign clean IDs like thm_1.s1, thm_1.s1.1, ...
    for idx, root in enumerate(roots, start=1):
        root.id = f"{id_prefix}.s{idx}"
        if root.children:
            _assign_nested_child_ids(root.children, root.id)

    return roots


def _assign_nested_child_ids(children: list[ProofStep], parent_id: str) -> None:
    for idx, child in enumerate(children, start=1):
        child.id = f"{parent_id}.{idx}"
        if child.children:
            _assign_nested_child_ids(child.children, child.id)


def _subtree_has_sorry(steps: list[ProofStep]) -> bool:
    return any(s.has_sorry or _subtree_has_sorry(s.children) for s in steps)


def _has_custom_axioms(axioms: list[str]) -> bool:
    """Flag any axiom outside Lean's standard logical foundation + sorryAx."""
    standard = {"propext", "Classical.choice", "Quot.sound", "sorryAx"}
    return any(ax not in standard for ax in axioms)


def build_proof_ir(raw: dict[str, Any]) -> ProofIR:
    """Convert raw Extract.lean JSON into a normalized ProofIR."""
    raw_theorems: list[dict[str, Any]] = raw.get("theorems", [])
    raw_steps: list[dict[str, Any]] = raw.get("steps", [])
    raw_diagnostics: list[dict[str, Any]] = raw.get("diagnostics", [])

    # Sort theorems deterministically (by span start if available, else name).
    def thm_sort_key(t: dict[str, Any]) -> tuple[int, int, str]:
        sp = t.get("span")
        if sp:
            return (int(sp["start_line"]), int(sp["start_col"]), str(t.get("name", "")))
        return (10**9, 10**9, str(t.get("name", "")))

    sorted_theorems = sorted(raw_theorems, key=thm_sort_key)

    # Track which raw steps are claimed by a theorem span.
    claimed_indices: set[int] = set()
    theorems_ir: list[TheoremIR] = []

    for idx, thm in enumerate(sorted_theorems, start=1):
        thm_id = f"thm_{idx}"
        thm_span = Span.from_dict(thm["span"]) if thm.get("span") else None

        matched_steps: list[dict[str, Any]] = []
        if thm_span is not None:
            for s_idx, step in enumerate(raw_steps):
                if s_idx in claimed_indices or "span" not in step:
                    continue
                if thm_span.contains(Span.from_dict(step["span"])):
                    matched_steps.append(step)
                    claimed_indices.add(s_idx)

        step_tree = _build_step_tree(matched_steps, thm_id)
        axioms = [str(a) for a in thm.get("axioms_used", [])]
        dependencies = [str(d) for d in thm.get("dependencies", []) if isinstance(d, str)]
        has_sorry = bool(thm.get("has_sorry", False)) or _subtree_has_sorry(step_tree)
        hyps = [
            HypothesisIR(
                name=str(h.get("name", "")),
                type=str(h.get("type", "")),
                binder_info=str(h.get("binder_info", "explicit")),
            )
            for h in thm.get("hypotheses", [])
            if isinstance(h, dict)
        ]

        theorems_ir.append(
            TheoremIR(
                id=thm_id,
                name=str(thm.get("name", thm_id)),
                type=str(thm.get("type", "")),
                span=thm_span,
                axioms_used=axioms,
                has_sorry=has_sorry,
                has_custom_axioms=_has_custom_axioms(axioms),
                hypotheses=hyps,
                conclusion=str(thm.get("conclusion", "")),
                dependencies=[str(d) for d in thm.get("dependencies", []) if isinstance(d, str)],
                steps=step_tree,
            )
        )

    # Fallback: if theorems did not include spans (current minimal Extract.lean),
    # and there is a single theorem, attach all steps directly to it.
    unclaimed_raw = [
        step for s_idx, step in enumerate(raw_steps) if s_idx not in claimed_indices
    ]
    unassigned_tree: list[ProofStep] = []

    if unclaimed_raw:
        if len(theorems_ir) == 1 and theorems_ir[0].span is None:
            theorems_ir[0].steps = _build_step_tree(unclaimed_raw, theorems_ir[0].id)
            theorems_ir[0].has_sorry = theorems_ir[0].has_sorry or _subtree_has_sorry(
                theorems_ir[0].steps
            )
        else:
            unassigned_tree = _build_step_tree(unclaimed_raw, "unassigned")

    diagnostics = [
        DiagnosticIR(
            severity=str(d.get("severity", "info")),
            line=int(d.get("line", 0)),
            col=int(d.get("col", 0)),
            message=str(d.get("message", "")),
        )
        for d in raw_diagnostics
    ]

    return ProofIR(
        file=str(raw.get("file", "")),
        theorems=theorems_ir,
        unassigned_steps=unassigned_tree,
        diagnostics=diagnostics,
        has_errors=any(d.severity == "error" for d in diagnostics),
        has_sorry=any(t.has_sorry for t in theorems_ir)
        or _subtree_has_sorry(unassigned_tree),
    )


def proof_ir_to_dict(ir: ProofIR) -> dict[str, Any]:
    return asdict(ir)


DEFAULT_OUT_DIR = Path("output/ir")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Convert Extract.lean JSON into nested Proof IR JSON."
    )
    parser.add_argument(
        "input",
        nargs="?",
        help="Path to Extract.lean JSON output (defaults to stdin).",
    )
    parser.add_argument(
        "-d",
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help=f"Directory for output Proof IR JSON files (default: {DEFAULT_OUT_DIR}).",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Optional explicit output file path (overrides --out-dir).",
    )
    args = parser.parse_args()

    if args.input:
        raw_text = Path(args.input).read_text(encoding="utf-8")
    else:
        raw_text = sys.stdin.read()

    raw_data = json.loads(raw_text)
    ir = build_proof_ir(raw_data)
    formatted = json.dumps(proof_ir_to_dict(ir), indent=2, ensure_ascii=False)

    if args.output:
        out_path = args.output
    else:
        lean_file = raw_data.get("file") or args.input or "proof"
        stem = Path(lean_file).stem
        out_path = args.out_dir / f"{stem}.ir.json"

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(formatted + "\n", encoding="utf-8")
    print(f"Wrote Proof IR to {out_path}")
    return 0
if __name__ == "__main__":
    raise SystemExit(main())