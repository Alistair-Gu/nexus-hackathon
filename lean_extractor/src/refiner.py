"""LLM prose refiner constrained to LoweredProof + StyleProfile + Validator."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from dataclasses import asdict
from pathlib import Path
from typing import Any

# Allow running directly as `python3 lean_extractor/src/refiner.py`.
_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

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
        "- Cite the corresponding IR step IDs in brackets (e.g., `[thm_1.s1]`)."
    ),
    "standard": (
        "Mode: STANDARD.\n"
        "- Produce a clear, textbook-quality mathematical proof.\n"
        "- Keep every hypothesis, subgoal, intermediate `have` claim, and justification.\n"
        "- Cite every IR step ID covered by each sentence/block in brackets (e.g., `[thm_1.s1.1]`)."
    ),
    "annotated": (
        "Mode: ANNOTATED.\n"
        "- Produce textbook prose interleaved with exact Lean types, tactic snippets, "
        "and before/after goal states copied verbatim from the IR.\n"
        "- Cite every IR step ID in brackets (e.g., `[thm_1.s1]`)."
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
        "4. Cite real IR step IDs inline in brackets (e.g. `[thm_1.s1]`) for every claim.\n"
        "5. Output ONLY valid JSON matching:\n"
        '   {"theorems": [{"id": "thm_1", "header": "...", "warnings": ["..."], '
        '"blocks": [{"text": "...", "ir_refs": ["thm_1.s1"]}]}]}\n'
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


def _post_json(url: str, headers: dict[str, str], body: dict[str, Any], timeout: int = 60) -> dict[str, Any]:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _call_openai_compat(system_prompt: str, user_prompt: str, model: str | None) -> str:
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    base_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/")
    chosen_model = model or os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
    payload = {
        "model": chosen_model,
        "temperature": 0.1,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    resp = _post_json(
        f"{base_url}/chat/completions",
        headers=headers,
        body=payload,
    )
    return str(resp["choices"][0]["message"]["content"])


def _call_gemini(system_prompt: str, user_prompt: str, model: str | None) -> str:
    api_key = os.environ["GEMINI_API_KEY"]
    chosen_model = model or os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{chosen_model}:generateContent?key={api_key}"
    )
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }
    resp = _post_json(
        url,
        headers={"Content-Type": "application/json"},
        body=payload,
    )
    return str(resp["candidates"][0]["content"]["parts"][0]["text"])


def _choose_backend(requested: str) -> str:
    if requested != "auto":
        return requested
    if os.environ.get("GEMINI_API_KEY"):
        return "gemini"
    if os.environ.get("OPENAI_API_KEY", "").strip() or os.environ.get("OPENAI_BASE_URL", "").strip():
        return "openai"
    return "none"


def _parse_llm_json(raw_text: str) -> dict[str, Any]:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    data = json.loads(cleaned)
    if not isinstance(data, dict):
        raise ValueError("LLM output must be a JSON object.")
    return data


def _build_deterministic_fallback(lowered_data: dict[str, Any], mode: str, reason: str) -> tuple[dict[str, Any], str]:
    """Build a valid fallback output directly from the lowered proof."""
    theorems_out: list[dict[str, Any]] = []

    def flatten_steps(steps: list[dict[str, Any]], depth: int = 0) -> list[dict[str, Any]]:
        blocks: list[dict[str, Any]] = []
        for s in steps:
            sid = str(s.get("ir_step_id") or s.get("id") or "")
            indent = "  " * depth
            line = f"{indent}- {s.get('text', '')} [{sid}]"
            if mode == "annotated":
                raw_tac = str(s.get("tactic_raw", "")).replace("\n", " ")
                before = s.get("goals_before", [])
                after = s.get("goals_after", [])
                line += (
                    f"\n{indent}  - Tactic: `{raw_tac}`"
                    f"\n{indent}  - Before: `{before}`"
                    f"\n{indent}  - After: `{after}`"
                )
            blocks.append({"text": line, "ir_refs": [sid] if sid else []})
            blocks.extend(flatten_steps(s.get("children", []), depth + 1))
        return blocks

    for thm in lowered_data.get("theorems", []):
        warnings = list(thm.get("warnings", []))
        blocks = flatten_steps(thm.get("steps", []))
        theorems_out.append(
            {
                "id": str(thm.get("id", "")),
                "name": str(thm.get("name", "")),
                "header": f"Theorem `{thm.get('name', '')}`: `{thm.get('statement', '')}`",
                "warnings": warnings,
                "blocks": blocks,
            }
        )

    md_lines = [
        f"# Proof Translation (`{mode}` mode) — `{lowered_data.get('file', '')}`",
        "",
        f"> **Note (deterministic fallback):** {reason}",
        "",
    ]
    for thm in theorems_out:
        md_lines.append(f"## {thm['header']}")
        for w in thm["warnings"]:
            md_lines.append(f"- **WARNING:** {w}")
        md_lines.append("")
        if thm["blocks"]:
            for b in thm["blocks"]:
                md_lines.append(b["text"])
        else:
            md_lines.append("_No tactic steps recorded._")
        md_lines.append("")

    structured = {"file": lowered_data.get("file", ""), "mode": mode, "theorems": theorems_out}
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