"""Single-command CLI for the Phase 1 Lean 4 -> Human Proof Translator MVP."""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict
from pathlib import Path

# Support imports whether ir_builder.py is in lean_extractor/ or lean_extractor/src/.
_HERE = Path(__file__).resolve().parent
_PARENT = _HERE.parent
for _p in (_HERE, _PARENT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from ir_builder import build_proof_ir, proof_ir_to_dict  # noqa: E402
from lean_runner import (  # noqa: E402
    default_extract_bin as _default_extract_bin,
    detect_lake_root as _detect_lake_root,
    resolve_project_dir,
    run_extractor as _run_extractor,
    uses_mathlib,
)
from lowerer import lower_proof_ir, render_markdown  # noqa: E402
from refiner import refine_proof  # noqa: E402
from style_memory import DEFAULT_PROFILE_PATH, load_profile  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Translate a self-contained Lean 4 file into a traceable English proof."
    )
    parser.add_argument("lean_file", type=Path, help="Path to the input .lean file.")
    parser.add_argument(
        "--mode",
        choices=("concise", "standard", "annotated"),
        default="standard",
        help="Translation detail mode (default: standard).",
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
        help="LLM backend for prose refinement (default: auto).",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Optional model name override for the chosen LLM backend.",
    )
    parser.add_argument(
        "--out-root",
        type=Path,
        default=Path("output"),
        help="Root directory containing ir/, lowered/, refined/, validation/ subfolders (default: output).",
    )
    parser.add_argument(
        "--extract-bin",
        type=Path,
        default=_default_extract_bin(),
        help="Path to the compiled Lean `extract` binary.",
    )
    parser.add_argument(
        "--project-dir",
        type=Path,
        default=None,
        help="Target Lake project root (for Mathlib or local imports). Auto-detected if omitted.",
    )
    args = parser.parse_args()

    t0 = time.perf_counter()
    stem = args.lean_file.stem

    # 1. Extract raw InfoTree JSON from Lean 4 (using target project's lake env when present).
    try:
        source_text = args.lean_file.read_text(encoding="utf-8") if args.lean_file.exists() else None
        project_dir = resolve_project_dir(
            lean_file=args.lean_file,
            source_text=source_text,
            explicit_project_dir=args.project_dir,
        )
        extract_timeout = 180 if (project_dir is not None or (source_text and uses_mathlib(source_text))) else 120
        raw_extract = _run_extractor(
            args.extract_bin,
            args.lean_file,
            project_dir=project_dir,
            timeout=extract_timeout,
        )
    except (FileNotFoundError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    # 2. Build nested Proof IR.
    ir_obj = build_proof_ir(raw_extract)
    ir_dict = proof_ir_to_dict(ir_obj)
    ir_path = args.out_root / "ir" / f"{stem}.ir.json"
    ir_path.parent.mkdir(parents=True, exist_ok=True)
    ir_path.write_text(json.dumps(ir_dict, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # 3. Deterministically lower Proof IR -> literal English outline.
    lowered_obj = lower_proof_ir(ir_dict)
    lowered_dict = asdict(lowered_obj)
    lowered_json_path = args.out_root / "lowered" / f"{stem}.lowered.json"
    lowered_md_path = args.out_root / "lowered" / f"{stem}.lowered.md"
    lowered_json_path.parent.mkdir(parents=True, exist_ok=True)
    lowered_json_path.write_text(
        json.dumps(lowered_dict, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    lowered_md_path.write_text(render_markdown(lowered_obj), encoding="utf-8")

    # 4. Refine with style profile + run fidelity validator.
    profile = load_profile(args.style, create_if_missing=True)
    structured, md, report, used_fallback = refine_proof(
        lowered_dict,
        profile,
        mode=args.mode,
        backend=args.backend,
        model=args.model,
    )

    refined_md_path = args.out_root / "refined" / f"{stem}.{args.mode}.md"
    refined_json_path = args.out_root / "refined" / f"{stem}.{args.mode}.json"
    refined_md_path.parent.mkdir(parents=True, exist_ok=True)
    refined_md_path.write_text(md, encoding="utf-8")
    refined_json_path.write_text(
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

    # 5. Save standalone validation report.
    val_path = args.out_root / "validation" / f"{stem}.validation.json"
    val_path.parent.mkdir(parents=True, exist_ok=True)
    val_path.write_text(
        json.dumps(asdict(report), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    elapsed = time.perf_counter() - t0
    mode_tag = "FALLBACK" if used_fallback else "REFINED"
    val_tag = "PASS" if report.passed else "FAIL"
    print(f"[{mode_tag} | {val_tag}] {args.lean_file} ({elapsed:.2f}s)")
    print(f"  IR:         {ir_path}")
    print(f"  Lowered:    {lowered_md_path}")
    print(f"  Refined:    {refined_md_path}")
    print(f"  Validation: {val_path}")
    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
