"""Unified Lean 4 runner interface (cold `lake env lean --json` + `extract` binary).

Phase 3's persistent LSP worker (`lean_repl.py`) implements the same `LeanBackend`
interface so callers can swap between cold and warm verification transparently.
"""

from __future__ import annotations

import json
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


def file_has_imports(source_text: str) -> bool:
    """Return True if a Lean source contains any top-level `import` statement."""
    return any(
        line.lstrip().startswith("import ")
        for line in source_text.splitlines()
    )


def detect_lake_root(lean_file: Path) -> Path | None:
    """Walk upward from `lean_file` to find the nearest Lake project root."""
    current = lean_file.resolve().parent
    for parent in (current, *current.parents):
        if (parent / "lakefile.lean").exists() or (parent / "lakefile.toml").exists():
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
    if source_text and file_has_imports(source_text) and lean_file is not None:
        return detect_lake_root(lean_file)
    return None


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
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"Extractor did not emit valid JSON: {exc}\nRaw stdout:\n{proc.stdout[:500]}"
        ) from exc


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
        use_lake = project_dir is not None or file_has_imports(code)
        cwd = str(project_dir.resolve()) if project_dir is not None else None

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
