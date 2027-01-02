"""LLM prose refiner constrained to LoweredProof + StyleProfile + Validator."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
from dataclasses import asdict
from pathlib import Path
from typing import Any

# Allow running directly as `python3 lean_extractor/src/refiner.py`.
_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from llm_client import (  # noqa: E402
    call_gemini as _call_gemini,
    call_openai_compat as _call_openai_compat,
    choose_backend as _choose_backend,
    parse_llm_json as _parse_llm_json,
)
from lowerer import lower_proof_ir, render_markdown  # noqa: E402
from style_memory import (  # noqa: E402
    DEFAULT_PROFILE_PATH,
    StyleProfile,
    format_style_instructions,
    load_profile,
)
from validator import (  # noqa: E402
    ValidationReport,
    format_violations_for_retry,
    validate_output,
)


DEFAULT_OUT_DIR = Path("output/refined")

MODE_INSTRUCTIONS: dict[str, str] = {
    "concise": (
        "Mode: CONCISE.\n"
        "- Produce a short, high-level proof sketch.\n"
        "- You may merge routine rewriting/simplification steps (`simp`, `rfl`, `rw`), "
        "but keep every hypothesis, case split, and `sorry`/custom-axiom warning visible.\n"
        "- Write complete, readable sentences. Do not write bullet lists or expose IR step IDs in the prose.\n"
        "- Put every covered IR step ID only in the block's `ir_refs` array."
    ),
    "standard": (
        "Mode: STANDARD.\n"
        "- Produce a clear, textbook-quality mathematical proof.\n"
        "- Keep every hypothesis, subgoal, intermediate `have` claim, and justification.\n"
        "- Write connected paragraphs with complete sentences. Avoid labels such as `Step 1`, raw Lean tactics, "
        "and bullet-style formatting unless they are genuinely needed.\n"
        "- Put every IR step ID covered by a paragraph only in that block's `ir_refs` array."
    ),
    "annotated": (
        "Mode: ANNOTATED.\n"
        "- Produce textbook prose interleaved with exact Lean types, tactic snippets, "
        "and before/after goal states copied verbatim from the IR.\n"
        "- Use short subsection labels only where they improve the reading experience.\n"
        "- Put every IR step ID only in the block's `ir_refs` array."
    ),
}


def _build_prompt(
    lowered: dict[str, Any],
    profile: StyleProfile,
    mode: str,
    retry_feedback: str | None = None,
) -> tuple[str, str]:
    system_prompt = (
        "You are a faithful Lean 4-to-English proof translator.\n"
        "Strict rules:\n"
        "1. Rely ONLY on the provided LoweredProof JSON. Do NOT invent steps, lemmas, or facts.\n"
        "2. Preserve all hypotheses, parameter names, quantifiers, and negations.\n"
        "3. Never hide `sorry`, `admit`, or custom axioms; disclose them prominently.\n"
        "4. Do not print IR step IDs in the prose; place real IDs in each block's `ir_refs` array.\n"
        "5. Prefer natural mathematical exposition over descriptions of tactic mechanics.\n"
        "6. Output each theorem as readable paragraphs, not a list of extracted tactics.\n"
        "7. Output ONLY valid JSON matching:\n"
        '   {"theorems": [{"id": "thm_1", "header": "...", "warnings": ["..."], '
        '"blocks": [{"text": "...", "ir_refs": ["thm_1.s1"]}]}]}\n'
        "8. Every theorem must have at least one non-empty human-readable block, even when its `steps` array is empty.\n"
        "9. An empty `steps` array usually means the proof was written in term mode. Explain the proof at a high level "
        "using the theorem statement and listed dependencies. The dependency list is transitive, not proof-term "
        "syntax, so name a dependency only when it clearly supports the statement and do not claim an exact "
        "application from the list alone. Do not invent hidden intermediate steps. If the term's derivation cannot "
        "be recovered, say so clearly instead of returning only the theorem header.\n"
    )

    user_parts = [
        MODE_INSTRUCTIONS[mode],
        "",
        format_style_instructions(profile),
        "",
        "LoweredProof JSON (authoritative source of truth):",
        json.dumps(lowered, indent=2, ensure_ascii=False),
    ]
    if retry_feedback:
        user_parts.extend(["", retry_feedback])

    return system_prompt, "\n".join(user_parts)


def _build_deterministic_fallback(lowered_data: dict[str, Any], mode: str, reason: str) -> tuple[dict[str, Any], str]:
    """Build a valid fallback output directly from the lowered proof."""
    theorems_out: list[dict[str, Any]] = []

    def flatten_steps(steps: list[dict[str, Any]], depth: int = 0) -> list[dict[str, Any]]:
        blocks: list[dict[str, Any]] = []
        for s in steps:
            sid = str(s.get("ir_step_id") or s.get("id") or "")
            line = str(s.get("text", "")).strip()
            if mode == "annotated":
                raw_tac = str(s.get("tactic_raw", "")).replace("\n", " ")
                before = s.get("goals_before", [])
                after = s.get("goals_after", [])
                line += (
                    f"\n\nLean tactic: `{raw_tac}`"
                    f"\n\nBefore: `{before}`"
                    f"\n\nAfter: `{after}`"
                )
            blocks.append({"text": line, "ir_refs": [sid] if sid else []})
            blocks.extend(flatten_steps(s.get("children", []), depth + 1))
        return blocks

    for thm in lowered_data.get("theorems", []):
        warnings = list(thm.get("warnings", []))
        blocks = flatten_steps(thm.get("steps", []))
        if not blocks:
            statement = str(thm.get("statement", "")).strip()
            statement_text = f" `{statement}`" if statement else ""
            blocks = [
                {
                    "text": (
                        f"The theorem states{statement_text}. No tactic-level proof steps were recorded, "
                        "so this term-mode proof cannot be expanded into intermediate steps here; Lean checks "
                        "the supplied proof term against the theorem statement."
                    ),
                    "ir_refs": [],
                }
            ]
        theorems_out.append(
            {
                "id": str(thm.get("id", "")),
                "name": str(thm.get("name", "")),
                "header": str(thm.get("name", "") or thm.get("id", "Theorem")),
                "warnings": warnings,
                "blocks": blocks,
            }
        )

    md_lines = [
        f"# Proof translation",
        "",
    ]
    for thm in theorems_out:
        md_lines.append(f"## {thm['header']}")
        for w in thm["warnings"]:
            md_lines.append(f"**Open obligation:** {w}")
        if thm["blocks"]:
            for b in thm["blocks"]:
                md_lines.append(b["text"])
        else:
            md_lines.append("No tactic steps were recorded.")
        md_lines.append("")

    structured = {
        "file": lowered_data.get("file", ""),
        "mode": mode,
        "theorems": theorems_out,
        "fallback_reason": reason,
    }
    return structured, "\n".join(md_lines).rstrip() + "\n"


def _render_refined_markdown(structured: dict[str, Any], lowered_data: dict[str, Any], mode: str) -> str:
    lines = [f"# Proof Translation (`{mode}` mode) — `{lowered_data.get('file', '')}`", ""]
    for thm in structured.get("theorems", []):
        header = thm.get("header") or f"Theorem `{thm.get('id', '')}`"
        lines.append(f"## {header}")
        for w in thm.get("warnings", []):
            lines.append(f"- **WARNING:** {w}")
        lines.append("")
        for block in thm.get("blocks", []):
            text = str(block.get("text", "")).strip()
            if text:
                lines.append(text)
                lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def refine_proof(
    lowered_data: dict[str, Any],
    profile: StyleProfile,
    mode: str = "standard",
    backend: str = "auto",
    model: str | None = None,
) -> tuple[dict[str, Any], str, ValidationReport, bool]:
    """Refine a LoweredProof dict; return (structured, markdown, report, used_fallback)."""
    chosen = _choose_backend(backend)
    if chosen == "none":
        reason = (
            "No LLM backend configured (set GEMINI_API_KEY or OPENAI_API_KEY, "
            "or configure an OpenAI-compatible endpoint with OPENAI_BASE_URL)."
        )
        structured, md = _build_deterministic_fallback(lowered_data, mode, reason)
        report = validate_output(lowered_data, structured, mode=mode)
        return structured, md, report, True

    call_fn = _call_gemini if chosen == "gemini" else _call_openai_compat
    retry_feedback: str | None = None
    last_error = ""

    for attempt in range(2):
        system_prompt, user_prompt = _build_prompt(lowered_data, profile, mode, retry_feedback)
        try:
            raw_reply = call_fn(system_prompt, user_prompt, model)
            structured = _parse_llm_json(raw_reply)
        except (urllib.error.URLError, KeyError, ValueError, json.JSONDecodeError) as exc:
            last_error = f"LLM call/parse failed on attempt {attempt + 1}: {exc}"
            retry_feedback = f"Return valid JSON only. Previous error: {exc}"
            continue

        report = validate_output(lowered_data, structured, mode=mode)
        if report.passed:
            md = _render_refined_markdown(structured, lowered_data, mode)
            return structured, md, report, False

        retry_feedback = format_violations_for_retry(report)
        last_error = f"Validation failed with {report.error_count} error(s)."

    fallback_reason = f"Refinement failed fidelity checks ({last_error}); fell back to lowered outline."
    structured, md = _build_deterministic_fallback(lowered_data, mode, fallback_reason)
    report = validate_output(lowered_data, structured, mode=mode)
    return structured, md, report, True


def _load_lowered_or_ir(input_data: dict[str, Any]) -> dict[str, Any]:
    """Accept either a LoweredProof JSON or a raw Proof IR JSON."""
    theorems = input_data.get("theorems", [])
    if theorems and "statement" in theorems[0]:
        return input_data
    # Convert Proof IR -> LoweredProof automatically.
    return asdict(lower_proof_ir(input_data))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Refine a LoweredProof JSON into idiomatic, traceable English."
    )
    parser.add_argument(
        "input",
        type=Path,
        help="Path to LoweredProof (.lowered.json) or Proof IR (.ir.json).",
    )
    parser.add_argument(
        "--mode",
        choices=("concise", "standard", "annotated"),
        default="standard",
        help="Detail mode (default: standard).",
    )
    parser.add_argument(
        "--style",
        type=Path,
        default=DEFAULT_PROFILE_PATH,
        help=f"Path to style profile JSON (default: {DEFAULT_PROFILE_PATH}).",
    )
    parser.add_argument(
        "--backend",
        choices=("auto", "gemini", "openai", "none"),
        default="auto",
        help="LLM backend to use (default: auto, falls back to 'none' if no key set).",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Optional model override for the chosen backend.",
    )
    parser.add_argument(
        "-d",
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help=f"Output folder for refined files (default: {DEFAULT_OUT_DIR}).",
    )
    args = parser.parse_args()

    raw_input = json.loads(args.input.read_text(encoding="utf-8"))
    lowered_data = _load_lowered_or_ir(raw_input)
    profile = load_profile(args.style, create_if_missing=True)

    structured, md, report, used_fallback = refine_proof(
        lowered_data,
        profile,
        mode=args.mode,
        backend=args.backend,
        model=args.model,
    )

    stem = Path(lowered_data.get("file") or args.input).stem
    args.out_dir.mkdir(parents=True, exist_ok=True)
    md_path = args.out_dir / f"{stem}.{args.mode}.md"
    json_path = args.out_dir / f"{stem}.{args.mode}.json"

    md_path.write_text(md, encoding="utf-8")
    json_path.write_text(
        json.dumps(
            {
                "mode": args.mode,
                "used_fallback": used_fallback,
                "refined": structured,
                "validation": asdict(report),
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    tag = "FALLBACK" if used_fallback else "REFINED"
    val = "PASS" if report.passed else "FAIL"
    print(f"[{tag} | {val}] Wrote {md_path} and {json_path}")
    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
