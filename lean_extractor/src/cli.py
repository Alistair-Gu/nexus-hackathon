"""Single-command CLI for the Phase 1 Lean 4 -> Human Proof Translator MVP."""

from __future__ import annotations

import argparse
import json
import subprocess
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
from lowerer import lower_proof_ir, render_markdown  # noqa: E402
from refiner import refine_proof  # noqa: E402
from style_memory import DEFAULT_PROFILE_PATH, load_profile  # noqa: E402


def _default_extract_bin() -> Path:
    candidates = [
        _PARENT / ".lake" / "build" / "bin" / "extract",
        Path("lean_extractor/.lake/build/bin/extract"),
        Path(".lake/build/bin/extract"),
    ]
    for c in candidates:
        if c.exists():
            return c
    return candidates[0]


def _run_extractor(extract_bin: Path, lean_file: Path) -> dict:
    if not extract_bin.exists():
        raise FileNotFoundError(
            f"Lean extractor binary not found at `{extract_bin}`. "
            "Run `lake build` inside `lean_extractor/` first."
        )
    if not lean_file.exists():
        raise FileNotFoundError(f"Lean file not found: `{lean_file}`")

    proc = subprocess.run(
        [str(extract_bin), str(lean_file)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"Extractor failed (exit {proc.returncode}):\n{proc.stderr.strip() or proc.stdout.strip()}"
        )
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"Extractor did not emit valid JSON: {exc}\nRaw stdout:\n{proc.stdout[:500]}"
        ) from exc

def _detect_lake_root(lean_file: Path) -> Path | None:
    """Walk upward from lean_file to find the nearest Lake project root."""
    current = lean_file.resolve().parent
    for parent in (current, *current.parents):
        if (parent / "lakefile.lean").exists() or (parent / "lakefile.toml").exists():
            return parent
    return None


def _run_extractor(
    extract_bin: Path,
    lean_file: Path,
    project_dir: Path | None = None,
) -> dict:
    if not extract_bin.exists():
        raise FileNotFoundError(
            f"Lean extractor binary not found at `{extract_bin}`. "
            "Run `lake build` inside `lean_extractor/` first."
        )
    if not lean_file.exists():
        raise FileNotFoundError(f"Lean file not found: `{lean_file}`")

    abs_bin = extract_bin.resolve()
    abs_file = lean_file.resolve()

    if project_dir is not None:
        if not project_dir.exists():
            raise FileNotFoundError(f"Project directory not found: `{project_dir}`")
        cmd = ["lake", "env", str(abs_bin), str(abs_file)]
        cwd = str(project_dir.resolve())
    else:
        cmd = [str(abs_bin), str(abs_file)]
        cwd = None

    proc = subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"Extractor failed (exit {proc.returncode}):\n{proc.stderr.strip() or proc.stdout.strip()}"
        )
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"Extractor did not emit valid JSON: {exc}\nRaw stdout:\n{proc.stdout[:500]}"
        ) from exc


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
        has_imports = any(
            line.lstrip().startswith("import ")
            for line in args.lean_file.read_text(encoding="utf-8").splitlines()
        )
        project_dir = args.project_dir or (_detect_lake_root(args.lean_file) if has_imports else None)
        raw_extract = _run_extractor(args.extract_bin, args.lean_file, project_dir=project_dir)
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
