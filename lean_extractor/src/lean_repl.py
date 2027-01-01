"""Persistent warm Lean 4 LSP backend driving `lake env lean --server` over stdio.

Implements `LeanBackend` from `lean_runner.py` so Phase 2/3 verification and
goal-state queries reuse a warm process (avoiding cold Mathlib `.olean` loads),
falling back automatically to `ColdLeanBackend` if the LSP server cannot run.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from lean_runner import (
    ColdLeanBackend,
    LeanBackend,
    LeanDiagnostic,
    SORRY_MESSAGE_RE,
    VerificationResult,
    resolve_project_dir,
)


def _lsp_sev_to_str(sev: int | None) -> str:
    # LSP DiagnosticSeverity: 1=Error, 2=Warning, 3=Information, 4=Hint
    if sev == 1:
        return "error"
    if sev == 2:
        return "warning"
    return "info"


class LeanLspBackend(LeanBackend):
    """Minimal JSON-RPC 2.0 client for Lean 4's built-in `--server` LSP mode."""

    def __init__(
        self,
        project_dir: Path | None = None,
        timeout: int = 120,
        fallback_to_cold: bool = True,
        server_cmd: list[str] | None = None,
    ) -> None:
        self.project_dir = project_dir.resolve() if project_dir is not None else None
        self.timeout = timeout
        self.fallback_to_cold = fallback_to_cold
        self._server_cmd = server_cmd
        self._proc: subprocess.Popen[bytes] | None = None
        self._reader_thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._cv = threading.Condition(self._lock)
        self._next_id = 1
        self._responses: dict[int, dict[str, Any]] = {}
        self._diagnostics: dict[str, tuple[int, list[dict[str, Any]]]] = {}
        self._file_versions: dict[str, int] = {}
        self._opened_uris: set[str] = set()
        self._closed = False
        self._tmpdir: tempfile.TemporaryDirectory[str] | None = None
        self._cold_fallback = ColdLeanBackend(timeout=timeout)

    def _start_if_needed(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            return
        cmd = self._server_cmd or (
            ["lake", "env", "lean", "--server"]
            if self.project_dir is not None
            else ["lean", "--server"]
        )
        self._proc = subprocess.Popen(
            cmd,
            cwd=str(self.project_dir) if self.project_dir is not None else None,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self._closed = False
        self._reader_thread = threading.Thread(target=self._reader_loop, daemon=True)
        self._reader_thread.start()

        root_uri = (
            self.project_dir.as_uri()
            if self.project_dir is not None
            else Path.cwd().resolve().as_uri()
        )
        self._request(
            "initialize",
            {
                "processId": None,
                "rootUri": root_uri,
                "capabilities": {
                    "textDocument": {
                        "publishDiagnostics": {"relatedInformation": True}
                    }
                },
            },
        )
        self._notify("initialized", {})

    def _send_message(self, payload: dict[str, Any]) -> None:
        assert self._proc is not None and self._proc.stdin is not None
        body = json.dumps(payload).encode("utf-8")
        header = f"Content-Length: {len(body)}\r\n\r\n".encode("ascii")
        self._proc.stdin.write(header + body)
        self._proc.stdin.flush()

    def _notify(self, method: str, params: dict[str, Any]) -> None:
        self._send_message({"jsonrpc": "2.0", "method": method, "params": params})

    def _request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            req_id = self._next_id
            self._next_id += 1
        self._send_message({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params})
        deadline = time.monotonic() + self.timeout
        with self._cv:
            while req_id not in self._responses:
                if self._closed or (self._proc is not None and self._proc.poll() is not None):
                    raise RuntimeError("Lean LSP server terminated unexpectedly.")
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(f"Lean LSP request `{method}` timed out after {self.timeout}s.")
                self._cv.wait(timeout=min(remaining, 0.25))
            return self._responses.pop(req_id)

    def _reader_loop(self) -> None:
        assert self._proc is not None and self._proc.stdout is not None
        stream = self._proc.stdout
        try:
            while True:
                content_length = 0
                while True:
                    line = stream.readline()
                    if not line:
                        return
                    if line in (b"\r\n", b"\n"):
                        break
                    if line.lower().startswith(b"content-length:"):
                        content_length = int(line.split(b":", 1)[1].strip())
                if content_length <= 0:
                    continue
                body = stream.read(content_length)
                if not body:
                    return
                msg = json.loads(body.decode("utf-8"))
                with self._cv:
                    if "id" in msg and ("result" in msg or "error" in msg):
                        self._responses[int(msg["id"])] = msg
                    elif msg.get("method") == "textDocument/publishDiagnostics":
                        params = msg.get("params") or {}
                        uri = str(params.get("uri", ""))
                        ver = int(params.get("version", self._file_versions.get(uri, 0)))
                        diags = list(params.get("diagnostics", []))
                        self._diagnostics[uri] = (ver, diags)
                    self._cv.notify_all()
        finally:
            with self._cv:
                self._closed = True
                self._cv.notify_all()

    def _uri_for_filename(self, filename: str) -> str:
        if self._tmpdir is None:
            self._tmpdir = tempfile.TemporaryDirectory(prefix="lean_lsp_")
        path = Path(self._tmpdir.name) / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        return path.resolve().as_uri()

    def _open_or_change(self, uri: str, code: str) -> int:
        with self._lock:
            ver = self._file_versions.get(uri, 0) + 1
            self._file_versions[uri] = ver
            is_open = uri in self._opened_uris
            if not is_open:
                self._opened_uris.add(uri)

        if not is_open:
            self._notify(
                "textDocument/didOpen",
                {
                    "textDocument": {
                        "uri": uri,
                        "languageId": "lean4",
                        "version": ver,
                        "text": code,
                    }
                },
            )
        else:
            self._notify(
                "textDocument/didChange",
                {
                    "textDocument": {"uri": uri, "version": ver},
                    "contentChanges": [{"text": code}],
                },
            )
        return ver

    def _wait_for_diagnostics(self, uri: str, min_version: int) -> list[dict[str, Any]]:
        deadline = time.monotonic() + self.timeout
        with self._cv:
            while True:
                entry = self._diagnostics.get(uri)
                if entry is not None and entry[0] >= min_version:
                    return entry[1]
                if self._closed or (self._proc is not None and self._proc.poll() is not None):
                    raise RuntimeError("Lean LSP server closed while awaiting diagnostics.")
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(f"Timed out waiting for diagnostics on {uri}.")
                self._cv.wait(timeout=min(remaining, 0.25))

    def plain_goal(self, filename: str, line: int, col: int) -> str | None:
        """Query `$/lean/plainGoal` at 0-indexed `(line, col)` in an opened document."""
        if self._proc is None or self._proc.poll() is not None:
            return None
        uri = self._uri_for_filename(filename)
        resp = self._request(
            "$/lean/plainGoal",
            {
                "textDocument": {"uri": uri},
                "position": {"line": line, "character": col},
            },
        )
        result = resp.get("result")
        if isinstance(result, dict):
            return result.get("rendered") or "\n".join(result.get("goals", []))
        return None

    def verify_code(
        self,
        code: str,
        filename: str = "Check.lean",
        project_dir: Path | None = None,
    ) -> VerificationResult:
        t0 = time.perf_counter()
        if project_dir is not None and self.project_dir is None:
            self.project_dir = project_dir.resolve()
        elif self.project_dir is None:
            auto_dir = resolve_project_dir(source_text=code)
            if auto_dir is not None:
                self.project_dir = auto_dir
        try:
            self._start_if_needed()
            uri = self._uri_for_filename(filename)
            ver = self._open_or_change(uri, code)
            raw_diags = self._wait_for_diagnostics(uri, ver)
        except Exception as exc:
            if self.fallback_to_cold:
                return self._cold_fallback.verify_code(code, filename=filename, project_dir=project_dir or self.project_dir)
            return VerificationResult(
                success=False,
                has_errors=True,
                has_sorry=False,
                diagnostics=[LeanDiagnostic(severity="error", line=0, col=0, message=f"LSP error: {exc}")],
                backend_name="lsp",
                elapsed_s=time.perf_counter() - t0,
            )

        diags: list[LeanDiagnostic] = []
        for d in raw_diags:
            rng = d.get("range") or {}
            start = rng.get("start") or {}
            end = rng.get("end") or {}
            diags.append(
                LeanDiagnostic(
                    severity=_lsp_sev_to_str(d.get("severity")),
                    line=int(start.get("line", 0)) + 1,  # Convert LSP 0-indexed -> 1-indexed
                    col=int(start.get("character", 0)),
                    end_line=int(end["line"]) + 1 if "line" in end else None,
                    end_col=int(end["character"]) if "character" in end else None,
                    message=str(d.get("message", "")).strip(),
                    raw=d,
                )
            )

        has_errors = any(d.severity == "error" for d in diags)
        has_sorry = any(SORRY_MESSAGE_RE.search(d.message) for d in diags)
        return VerificationResult(
            success=not has_errors,
            has_errors=has_errors,
            has_sorry=has_sorry,
            diagnostics=diags,
            backend_name="lsp",
            elapsed_s=time.perf_counter() - t0,
        )

    def close(self) -> None:
        if self._proc is not None:
            if self._proc.poll() is None:
                try:
                    self._request("shutdown", {})
                    self._notify("exit", {})
                except Exception:
                    pass
                try:
                    self._proc.terminate()
                    self._proc.wait(timeout=2)
                except Exception:
                    self._proc.kill()
            for stream in (self._proc.stdin, self._proc.stdout, self._proc.stderr):
                if stream is not None:
                    try:
                        stream.close()
                    except Exception:
                        pass
        self._proc = None
        if self._tmpdir is not None:
            self._tmpdir.cleanup()
            self._tmpdir = None
