"""Unified Lean 4 runner interface (cold `lake env lean --json` + `extract` binary).

Phase 3's persistent LSP worker (`lean_repl.py`) implements the same `LeanBackend`
interface so callers can swap between cold and warm verification transparently.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


_HERE = Path(__file__).resolve().parent
_PARENT = _HERE.parent
SORRY_MESSAGE_RE = re.compile(r"declaration uses 'sorry'|sorryAx|\badmit\b", re.IGNORECASE)
_IMPORT_LINE_RE = re.compile(
    r"^(?:public\s+|meta\s+)*import\s+(?:all\s+)?([A-Za-z_][A-Za-z0-9_'.]*)"
)
_HEADER_STOP_RE = re.compile(
    r"^(?:@\[|#|theorem\b|lemma\b|def\b|abbrev\b|example\b|structure\b|"
    r"inductive\b|class\b|instance\b|axiom\b|opaque\b|constant\b|"
    r"namespace\b|section\b|end\b|open\b|variable\b|universe\b|"
    r"set_option\b|attribute\b|notation\b|infix\b|infixl\b|infixr\b|"
    r"prefix\b|postfix\b|syntax\b|macro\b|elab\b|public\s+section\b|"
    r"private\b|protected\b|noncomputable\b|unsafe\b|partial\b|assert_not_exists\b)"
)
_MISSING_MATHLIB_RE = re.compile(
    r"unknown module prefix ['`]Mathlib['`]|object file .*Mathlib", re.IGNORECASE
)


@dataclass
class LeanDiagnostic:
    severity: str  # "error" | "warning" | "info"
    line: int
    col: int
    message: str
    end_line: int | None = None
    end_col: int | None = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class VerificationResult:
    success: bool
    has_errors: bool
    has_sorry: bool
    diagnostics: list[LeanDiagnostic] = field(default_factory=list)
    raw_stdout: str = ""
    raw_stderr: str = ""
    exit_code: int = 0
    backend_name: str = "cold"
    elapsed_s: float = 0.0
    goals: list[str] = field(default_factory=list)


def default_extract_bin() -> Path:
    candidates = [
        _PARENT / ".lake" / "build" / "bin" / "extract",
        _PARENT / ".lake" / "build" / "bin" / "extract.exe",
        Path("lean_extractor/.lake/build/bin/extract"),
        Path("lean_extractor/.lake/build/bin/extract.exe"),
        Path(".lake/build/bin/extract"),
        Path(".lake/build/bin/extract.exe"),
    ]
    for c in candidates:
        if c.exists():
            return c
    return candidates[0]


def _strip_lean_comments(source_text: str) -> str:
    """Remove `--` line comments and nested `/- ... -/` block comments, preserving newlines."""
    out: list[str] = []
    i = 0
    n = len(source_text)
    block_depth = 0
    while i < n:
        ch = source_text[i]
        nxt = source_text[i + 1] if i + 1 < n else ""
        if block_depth > 0:
            if ch == "/" and nxt == "-":
                block_depth += 1
                i += 2
            elif ch == "-" and nxt == "/":
                block_depth -= 1
                i += 2
            elif ch == "\n":
                out.append("\n")
                i += 1
            else:
                i += 1
            continue
        if ch == "/" and nxt == "-":
            block_depth = 1
            i += 2
        elif ch == "-" and nxt == "-":
            nl = source_text.find("\n", i)
            if nl < 0:
                break
            out.append("\n")
            i = nl + 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def extract_imported_modules(source_text: str) -> list[str]:
    """Extract module names imported in a Lean 4 file header (including `module` syntax)."""
    cleaned = _strip_lean_comments(source_text)
    modules: list[str] = []
    for raw_line in cleaned.splitlines():
        line = raw_line.strip()
        if not line or line == "module":
            continue
        match = _IMPORT_LINE_RE.match(line)
        if match:
            mod = match.group(1)
            if mod not in modules:
                modules.append(mod)
            continue
        if _HEADER_STOP_RE.match(line):
            break
    return modules


def file_has_imports(source_text: str) -> bool:
    """Return True if a Lean source contains any header import statement."""
    return bool(extract_imported_modules(source_text))


def uses_mathlib(source_text: str) -> bool:
    """Return True if a Lean source imports any `Mathlib` module."""
    return any(
        mod == "Mathlib" or mod.startswith("Mathlib.")
        for mod in extract_imported_modules(source_text)
    )


def default_mathlib_project_dir() -> Path:
    """Return the path to the optional, opt-in Mathlib Lake project inside `lean_extractor/`."""
    return _PARENT / "mathlib_project"


def is_lake_root(directory: Path) -> bool:
    """Return True if `directory` contains a `lakefile.lean` or `lakefile.toml`."""
    return (directory / "lakefile.lean").exists() or (directory / "lakefile.toml").exists()


def lake_project_has_mathlib(project_dir: Path | None) -> bool:
    """Return True if `project_dir` is a Lake project configured with Mathlib."""
    if project_dir is None or not project_dir.is_dir() or not is_lake_root(project_dir):
        return False
    if (project_dir / ".lake" / "packages" / "mathlib").is_dir():
        return True
    manifest = project_dir / "lake-manifest.json"
    if manifest.is_file():
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return False
        packages = data.get("packages") or []
        if isinstance(packages, list):
            for pkg in packages:
                if isinstance(pkg, dict) and str(pkg.get("name", "")).lower() == "mathlib":
                    return True
    return False


def detect_mathlib_project_dir() -> Path | None:
    """Locate a configured Mathlib Lake project via env var or the opt-in repo folder."""
    for env_name in ("MATHLIB_PROJECT_DIR", "LEAN_MATHLIB_PROJECT_DIR"):
        raw = os.environ.get(env_name, "").strip()
        if raw:
            candidate = Path(raw).expanduser().resolve()
            if candidate.is_dir() and is_lake_root(candidate):
                return candidate
    opt_in = default_mathlib_project_dir()
    if lake_project_has_mathlib(opt_in):
        return opt_in.resolve()
    return None


def detect_lake_root(lean_file: Path) -> Path | None:
    """Walk upward from `lean_file` to find the nearest Lake project root."""
    current = lean_file.resolve().parent
    for parent in (current, *current.parents):
        if is_lake_root(parent):
            return parent
    return None


def resolve_project_dir(
    lean_file: Path | None = None,
    source_text: str | None = None,
    explicit_project_dir: Path | None = None,
) -> Path | None:
    """Determine which Lake project directory (if any) to run Lean inside."""
    if explicit_project_dir is not None:
        return explicit_project_dir.resolve()
    if source_text is None and lean_file is not None and lean_file.exists():
        source_text = lean_file.read_text(encoding="utf-8")
    if not source_text or not file_has_imports(source_text):
        return None
    needs_mathlib = uses_mathlib(source_text)
    nearest_root = detect_lake_root(lean_file) if lean_file is not None else None
    if nearest_root is not None:
        if not needs_mathlib or lake_project_has_mathlib(nearest_root):
            return nearest_root
        mathlib_dir = detect_mathlib_project_dir()
        if mathlib_dir is not None:
            return mathlib_dir
        return nearest_root
    if needs_mathlib:
        return detect_mathlib_project_dir()
    return None


def annotate_missing_mathlib_diagnostics(
    payload: dict[str, Any],
    source_text: str,
    project_dir: Path | None = None,
) -> dict[str, Any]:
    """Append an actionable setup hint when Lean cannot locate imported Mathlib modules."""
    if not uses_mathlib(source_text):
        return payload
    diagnostics = payload.get("diagnostics")
    if not isinstance(diagnostics, list):
        return payload
    has_missing = any(
        isinstance(d, dict) and _MISSING_MATHLIB_RE.search(str(d.get("message", "")))
        for d in diagnostics
    )
    if not has_missing:
        return payload
    if project_dir is not None:
        checked = f"`{project_dir}` does not have Mathlib installed"
    else:
        checked = "no Mathlib Lake project was found"
    hint = (
        f"\n\nHint: This file imports Mathlib modules, but {checked}. "
        "Either point to an existing Mathlib project (matching Lean toolchain) via "
        "`--project-dir` / `MATHLIB_PROJECT_DIR` / the workbench project field, "
        "or initialize the optional project with `bash lean_extractor/mathlib_project/setup.sh`."
    )
    updated: list[Any] = []
    appended = False
    for d in diagnostics:
        if (
            not appended
            and isinstance(d, dict)
            and _MISSING_MATHLIB_RE.search(str(d.get("message", "")))
        ):
            copy = dict(d)
            copy["message"] = str(d.get("message", "")).rstrip() + hint
            updated.append(copy)
            appended = True
        else:
            updated.append(d)
    result = dict(payload)
    result["diagnostics"] = updated
    return result


def run_extractor(
    extract_bin: Path,
    lean_file: Path,
    project_dir: Path | None = None,
    timeout: int = 120,
) -> dict[str, Any]:
    """Run compiled `Extract.lean` binary and return its parsed JSON payload."""
    if not extract_bin.exists():
        raise FileNotFoundError(
            f"Lean extractor binary not found at `{extract_bin}`. "
            "Run `lake build` inside `lean_extractor/` first."
        )
    if not lean_file.exists():
        raise FileNotFoundError(f"Lean file not found: `{lean_file}`")

    abs_bin = extract_bin.resolve()
    abs_file = lean_file.resolve()

    if project_dir is None:
        project_dir = _PARENT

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
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"Extractor failed (exit {proc.returncode}):\n"
            f"{proc.stderr.strip() or proc.stdout.strip()}"
        )
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"Extractor did not emit valid JSON: {exc}\nRaw stdout:\n{proc.stdout[:500]}"
        ) from exc
    try:
        source_text = abs_file.read_text(encoding="utf-8")
    except OSError:
        source_text = ""
    return annotate_missing_mathlib_diagnostics(payload, source_text, project_dir=project_dir)


def parse_lean_json_diagnostics(stdout: str, stderr: str = "") -> list[LeanDiagnostic]:
    """Parse newline-delimited JSON diagnostics emitted by `lean --json`."""
    diags: list[LeanDiagnostic] = []
    combined_lines = stdout.splitlines()
    for line in combined_lines:
        stripped = line.strip()
        if not stripped:
            continue
        if not stripped.startswith("{"):
            continue
        try:
            obj = json.loads(stripped)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict):
            continue
        pos = obj.get("pos") or {}
        end_pos = obj.get("endPos") or {}
        sev = str(obj.get("severity", "info")).lower()
        if sev == "information":
            sev = "info"
        data = str(obj.get("data", "")).strip()
        diags.append(
            LeanDiagnostic(
                severity=sev,
                line=int(pos.get("line", 0)),
                col=int(pos.get("column", 0)),
                end_line=int(end_pos["line"]) if "line" in end_pos else None,
                end_col=int(end_pos["column"]) if "column" in end_pos else None,
                message=data,
                raw=obj,
            )
        )

    # Fallback: if stdout produced no JSON objects but stderr has an error message.
    if not diags and stderr.strip():
        diags.append(
            LeanDiagnostic(
                severity="error",
                line=0,
                col=0,
                message=stderr.strip(),
            )
        )
    return diags


class LeanBackend(ABC):
    """Abstract interface for verifying Lean 4 source snippets."""

    @abstractmethod
    def verify_code(
        self,
        code: str,
        filename: str = "Check.lean",
        project_dir: Path | None = None,
    ) -> VerificationResult:
        """Typecheck `code` and return structured diagnostics."""

    def close(self) -> None:
        """Release any held resources (no-op for stateless backends)."""


class ColdLeanBackend(LeanBackend):
    """Stateless verification runner invoking `lake env lean --json` (or `lean --json`)."""

    def __init__(self, timeout: int = 120) -> None:
        self.timeout = timeout

    def verify_code(
        self,
        code: str,
        filename: str = "Check.lean",
        project_dir: Path | None = None,
    ) -> VerificationResult:
        t0 = time.perf_counter()
        resolved_project_dir = (
            project_dir.resolve()
            if project_dir is not None
            else resolve_project_dir(source_text=code)
        )
        use_lake = resolved_project_dir is not None or file_has_imports(code)
        cwd = str(resolved_project_dir) if resolved_project_dir is not None else None

        with tempfile.TemporaryDirectory(prefix="lean_check_") as tmpdir:
            target = Path(tmpdir) / filename
            target.write_text(code, encoding="utf-8")
            cmd = (
                ["lake", "env", "lean", "--json", str(target)]
                if use_lake
                else ["lean", "--json", str(target)]
            )
            try:
                proc = subprocess.run(
                    cmd,
                    cwd=cwd,
                    capture_output=True,
                    text=True,
                    timeout=self.timeout,
                    check=False,
                )
            except FileNotFoundError as exc:
                return VerificationResult(
                    success=False,
                    has_errors=True,
                    has_sorry=False,
                    diagnostics=[
                        LeanDiagnostic(
                            severity="error",
                            line=0,
                            col=0,
                            message=f"Lean executable not found: {exc}",
                        )
                    ],
                    exit_code=127,
                    backend_name="cold",
                    elapsed_s=time.perf_counter() - t0,
                )
            except subprocess.TimeoutExpired:
                return VerificationResult(
                    success=False,
                    has_errors=True,
                    has_sorry=False,
                    diagnostics=[
                        LeanDiagnostic(
                            severity="error",
                            line=0,
                            col=0,
                            message=f"Lean verification timed out after {self.timeout}s.",
                        )
                    ],
                    exit_code=124,
                    backend_name="cold",
                    elapsed_s=time.perf_counter() - t0,
                )

        # Toolchain managers such as elan may print a non-fatal release-check
        # warning to stderr even when Lean exits successfully. Only treat stderr
        # as a fallback diagnostic when the compiler command itself failed.
        diags = parse_lean_json_diagnostics(
            proc.stdout,
            proc.stderr if proc.returncode != 0 else "",
        )
        has_errors = proc.returncode != 0 or any(d.severity == "error" for d in diags)
        has_sorry = any(SORRY_MESSAGE_RE.search(d.message) for d in diags) or bool(
            re.search(r"\b(sorry|admit)\b", code)
        )
        return VerificationResult(
            success=not has_errors,
            has_errors=has_errors,
            has_sorry=has_sorry,
            diagnostics=diags,
            raw_stdout=proc.stdout,
            raw_stderr=proc.stderr,
            exit_code=proc.returncode,
            backend_name="cold",
            elapsed_s=time.perf_counter() - t0,
        )
