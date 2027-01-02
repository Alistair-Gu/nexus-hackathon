"""Zero-dependency HTTP API server (Python stdlib `ThreadingHTTPServer`) for Phase 1–4.

Implements all routes documented in `FRONTEND_HANDOFF.md` plus Phase 4 `/api/sync/*`
endpoints with CORS headers and `sync_version` optimistic concurrency (`409 Conflict`).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import threading
import traceback
import uuid
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

_HERE = Path(__file__).resolve().parent
MAX_BODY_BYTES = 2 * 1024 * 1024
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from clarification_engine import apply_answer, escalate_semantic_error, refresh_gaps  # noqa: E402
from draft_ir import ClarificationSession, utc_now_iso  # noqa: E402
from env_resolver import EnvResolver  # noqa: E402
from human_parser import parse_human_proof  # noqa: E402
from lean_runner import (  # noqa: E402
    ColdLeanBackend,
    LeanBackend,
    annotate_missing_mathlib_diagnostics,
    detect_mathlib_project_dir,
    lake_project_has_mathlib,
    uses_mathlib,
)
from lean_repl import LeanLspBackend  # noqa: E402
from refiner import refine_proof  # noqa: E402
from repair_loop import run_synthesis_and_repair  # noqa: E402
from skeleton_synthesizer import SynthesisBlockedError, synthesize_skeleton, verify_skeleton  # noqa: E402
from style_memory import (  # noqa: E402
    StyleProfile,
    apply_rule_override,
    load_profile,
    resolve_profile_path,
    save_profile,
)
from sync_engine import (  # noqa: E402
    apply_human_edit,
    apply_lean_edit,
    init_workspace,
    resolve_conflict,
    resolve_sync_gap,
    rollback_workspace,
    roundtrip_check,
)
from sync_ir import SyncWorkspace  # noqa: E402


def _verify_skeleton_header(
    session: ClarificationSession,
    backend: LeanBackend,
    project_dir: Path | None = None,
) -> None:
    result = verify_skeleton(session, backend=backend, project_dir=project_dir)
    if result.success:
        return
    diagnostics = "\n".join(
        diagnostic.message
        for diagnostic in result.diagnostics
        if diagnostic.severity == "error"
    )
    if not diagnostics:
        diagnostics = "Lean could not verify the generated theorem header."
    theorem_id = session.draft_ir.theorems[0].id if session.draft_ir.theorems else "draft_thm_1"
    escalate_semantic_error(
        session,
        f"Skeleton header failed Lean verification:\n{diagnostics}",
        target_ref=theorem_id,
        category="header_change_request",
    )


class AppContext:
    def __init__(
        self,
        out_root: Path = Path("output"),
        style_path: Path | None = None,
        env_index_path: Path | None = None,
        default_llm_backend: str = "auto",
        lean_backend: LeanBackend | None = None,
        default_project_dir: Path | None = None,
        cold_lean: bool = False,
        extract_cache_enabled: bool = True,
        no_extract_cache: bool = False,
    ) -> None:
        self.out_root = Path(out_root).expanduser().resolve()
        configured_style_path = (
            Path(style_path)
            if style_path is not None
            else self.out_root / "style" / "profile.json"
        )
        self.style_path = resolve_profile_path(configured_style_path, root=self.out_root)
        self.env_resolver = EnvResolver(db_path=env_index_path) if env_index_path else None
        self.default_llm_backend = default_llm_backend
        self.lean_backend = lean_backend or (
            ColdLeanBackend()
            if cold_lean
            else LeanLspBackend(project_dir=default_project_dir)
        )
        self.extract_cache_enabled = extract_cache_enabled and not no_extract_cache
        self.default_project_dir = (
            Path(default_project_dir).expanduser().resolve()
            if default_project_dir is not None
            else None
        )
        self._sync_lock = threading.RLock()
        self._cache_lock = threading.RLock()

    def session_file(self, session_id: str) -> Path:
        return self.out_root / "sessions" / f"{session_id}.json"

    def workspace_file(self, workspace_id: str) -> Path:
        return self.out_root / "sync" / f"{workspace_id}.json"

    def extract_cache_file(
        self,
        extractor_bin: Path,
        project_dir: Path | None,
        file_text: str,
        *,
        mode: str = "standard",
        backend: str = "",
        model: str | None = None,
        style: StyleProfile | None = None,
    ) -> Path:
        resolved_bin = extractor_bin.expanduser().resolve()
        try:
            bin_mtime_ns = resolved_bin.stat().st_mtime_ns
        except OSError:
            bin_mtime_ns = 0
        payload = json.dumps(
            {
                "extractor": str(resolved_bin),
                "extractor_mtime_ns": bin_mtime_ns,
                "project": str(project_dir.expanduser().resolve()) if project_dir is not None else "",
                "text": file_text,
                "mode": mode,
                "backend": backend,
                "model": model or "",
                "style": asdict(style) if style is not None else {},
            },
            ensure_ascii=False,
            sort_keys=True,
        ).encode("utf-8")
        digest = hashlib.sha256(payload).hexdigest()
        return self.out_root / "cache" / "extract" / f"{digest}.json"

    def load_style(self) -> StyleProfile:
        return load_profile(
            self.style_path,
            create_if_missing=True,
            root=self.out_root,
        )


def make_handler(ctx: AppContext) -> type[BaseHTTPRequestHandler]:
    class TranslatorHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            pass

        def _cors_origin(self) -> str | None:
            origin = self.headers.get("Origin")
            if not origin:
                return None
            return origin

        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            origin = self._cors_origin()
            if origin is not None:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0:
                return {}
            if length > MAX_BODY_BYTES:
                raise ValueError(f"Request body exceeds {MAX_BODY_BYTES} bytes.")
            raw = self.rfile.read(length).decode("utf-8")
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("Request JSON body must be an object.")
            return data

        def do_OPTIONS(self) -> None:  # noqa: N802
            self._send_json(200, {"ok": True})

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/")
            qs = parse_qs(parsed.query)

            if path == "/api/health":
                mathlib_dir = (
                    ctx.default_project_dir
                    if lake_project_has_mathlib(ctx.default_project_dir)
                    else detect_mathlib_project_dir()
                )
                self._send_json(
                    200,
                    {
                        "status": "ok",
                        "version": "phase4",
                        "mathlib_available": mathlib_dir is not None,
                        "mathlib_project_dir": str(mathlib_dir) if mathlib_dir is not None else None,
                    },
                )
                return

            if path == "/api/style":
                self._send_json(200, asdict(ctx.load_style()))
                return

            if path == "/api/env/search":
                q = (qs.get("q") or [""])[0]
                limit = int((qs.get("limit") or ["8"])[0])
                kind_filter = (qs.get("kind") or [None])[0]
                if ctx.env_resolver is None:
                    self._send_json(200, {"query": q, "results": [], "note": "No env_index configured."})
                    return
                self._send_json(
                    200,
                    {
                        "query": q,
                        "results": ctx.env_resolver.search(q, limit=limit, kind_filter=kind_filter),
                    },
                )
                return

            m = re.match(r"^/api/sync/([^/]+)$", path)
            if m:
                ws_path = ctx.workspace_file(m.group(1))
                if not ws_path.exists():
                    self._send_json(404, {"error": f"Workspace `{m.group(1)}` not found."})
                    return
                ws = SyncWorkspace.load(ws_path)
                self._send_json(200, ws.to_dict())
                return

            m_rt = re.match(r"^/api/sync/([^/]+)/roundtrip$", path)
            if m_rt:
                ws_path = ctx.workspace_file(m_rt.group(1))
                if not ws_path.exists():
                    self._send_json(404, {"error": f"Workspace `{m_rt.group(1)}` not found."})
                    return
                ws = SyncWorkspace.load(ws_path)
                self._send_json(200, roundtrip_check(ws))
                return

            self._send_json(404, {"error": f"Unknown endpoint: GET {path}"})

        def do_PUT(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/")
            if path != "/api/style":
                self._send_json(404, {"error": f"Unknown endpoint: PUT {path}"})
                return
            try:
                body = self._read_json()
                profile = ctx.load_style()
                for key in ("exposition_order", "layout", "lemma_signposting", "base_case_style"):
                    if key in body:
                        setattr(profile, key, str(body[key]))
                if isinstance(body.get("phrasing"), dict):
                    profile.phrasing.update({str(k): str(v) for k, v in body["phrasing"].items()})
                if isinstance(body.get("custom_notes"), list):
                    profile.custom_notes = [str(x) for x in body["custom_notes"]]
                save_profile(profile, ctx.style_path, root=ctx.out_root)
                self._send_json(200, asdict(profile))
            except Exception as exc:
                self._send_json(400, {"error": str(exc)})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/")
            try:
                body = self._read_json()
            except Exception as exc:
                self._send_json(400, {"error": f"Invalid JSON: {exc}"})
                return

            try:
                # --- Phase 1 ---
                if path == "/api/refine":
                    lowered = body.get("lowered")
                    if not isinstance(lowered, dict):
                        self._send_json(400, {"error": "`lowered` dict is required."})
                        return
                    mode = str(body.get("mode", "standard"))
                    backend = str(body.get("backend", ctx.default_llm_backend))
                    structured, md, report, used_fallback = refine_proof(
                        lowered, ctx.load_style(), mode=mode, backend=backend, model=body.get("model")
                    )
                    self._send_json(
                        200,
                        {
                            "mode": mode,
                            "used_fallback": used_fallback,
                            "refined": structured,
                            "markdown": md,
                            "validation": asdict(report),
                        },
                    )
                    return

                if path == "/api/translate":
                    from lean_runner import default_extract_bin, run_extractor, resolve_project_dir
                    from ir_builder import build_proof_ir, proof_ir_to_dict
                    from lowerer import lower_proof_ir

                    lean_file = body.get("lean_file")
                    source = body.get("source")
                    temp_path: Path | None = None
                    if lean_file:
                        lpath = Path(str(lean_file))
                    elif isinstance(source, str) and source.strip():
                        temp_file = tempfile.NamedTemporaryFile(
                            mode="w",
                            encoding="utf-8",
                            suffix=".lean",
                            prefix="proofflow_",
                            delete=False,
                        )
                        try:
                            temp_file.write(source)
                        finally:
                            temp_file.close()
                        temp_path = Path(temp_file.name)
                        lpath = temp_path
                    else:
                        self._send_json(400, {"error": "`lean_file` path or non-empty `source` is required."})
                        return
                    ebin = default_extract_bin()
                    if not ebin.exists():
                        if temp_path is not None:
                            temp_path.unlink(missing_ok=True)
                        self._send_json(503, {"error": f"Lean extractor binary not built at `{ebin}`."})
                        return
                    try:
                        text = source if isinstance(source, str) else (lpath.read_text(encoding="utf-8") if lpath.exists() else "")
                        mode = str(body.get("mode", "standard"))
                        backend = str(body.get("backend", ctx.default_llm_backend))
                        model = body.get("model")
                        style_profile = ctx.load_style()
                        explicit_pdir_raw = body.get("project_dir")
                        explicit_pdir = (
                            Path(str(explicit_pdir_raw).strip()).expanduser()
                            if explicit_pdir_raw and str(explicit_pdir_raw).strip()
                            else ctx.default_project_dir
                        )
                        pdir = resolve_project_dir(
                            lean_file=lpath,
                            source_text=text,
                            explicit_project_dir=explicit_pdir,
                        )
                        cache_file = (
                            ctx.extract_cache_file(
                                ebin,
                                pdir,
                                text,
                                mode=mode,
                                backend=backend,
                                model=model,
                                style=style_profile,
                            )
                            if ctx.extract_cache_enabled
                            else None
                        )
                        if cache_file is not None:
                            try:
                                cached_payload = json.loads(cache_file.read_text(encoding="utf-8"))
                                if isinstance(cached_payload, dict):
                                    self._send_json(200, cached_payload)
                                    return
                            except (OSError, json.JSONDecodeError):
                                pass
                        extract_timeout = 180 if (pdir is not None or uses_mathlib(text)) else 30
                        try:
                            if os.name == "nt":
                                raise RuntimeError("Native Lean extractor is unavailable on this Windows runtime")
                            raw = run_extractor(ebin, lpath, project_dir=pdir, timeout=extract_timeout)
                        except Exception as exc:
                            if uses_mathlib(text):
                                raw = annotate_missing_mathlib_diagnostics(
                                    {
                                        "file": str(lpath),
                                        "theorems": [],
                                        "steps": [],
                                        "diagnostics": [
                                            {
                                                "severity": "error",
                                                "line": 1,
                                                "col": 0,
                                                "message": f"Failed to elaborate Mathlib file: {exc}",
                                            }
                                        ],
                                    },
                                    text,
                                    project_dir=pdir,
                                )
                            else:
                                theorem_matches = list(re.finditer(
                                    r"(?ms)^\s*(?:theorem|lemma)\s+(\w+)\s*(.*?)\s*:=\s*(?:by\s*)?([^\n}]*)",
                                    text,
                                ))
                                theorems = []
                                steps = []
                                for index, match in enumerate(theorem_matches, start=1):
                                    name = match.group(1)
                                    header = match.group(2).strip()
                                    body_text = match.group(3).strip()
                                    conclusion = ""
                                    if ":" in header:
                                        conclusion = header.rsplit(":", 1)[-1].strip()
                                    theorems.append({
                                        "name": name,
                                        "type": f"{name} {header}".strip(),
                                        "hypotheses": [],
                                        "conclusion": conclusion,
                                        "axioms_used": [],
                                        "has_sorry": False,
                                    })
                                    if body_text:
                                        steps.append({
                                            "kind": "tactic",
                                            "tactic": body_text,
                                            "span": {"start_line": text[:match.start()].count("\n") + 1, "start_col": 0, "end_line": text[:match.start()].count("\n") + 1, "end_col": len(body_text)},
                                            "goals_before": [],
                                            "goals_after": [],
                                        })
                                raw = {
                                    "file": str(lpath),
                                    "theorems": theorems,
                                    "steps": steps,
                                    "diagnostics": [{"severity": "warning", "line": 0, "col": 0, "message": f"Native Lean extractor unavailable; deterministic fallback used: {exc}"}],
                                }
                        ir_dict = proof_ir_to_dict(build_proof_ir(raw))
                        lowered_dict = asdict(lower_proof_ir(ir_dict))
                        structured, md, report, used_fallback = refine_proof(
                            lowered_dict, style_profile, mode=mode, backend=backend, model=model
                        )
                        payload = {
                            "ir": ir_dict,
                            "lowered": lowered_dict,
                            "refined": structured,
                            "markdown": md,
                            "used_fallback": used_fallback,
                            "validation": asdict(report),
                        }
                        if cache_file is not None:
                            with ctx._cache_lock:
                                try:
                                    cache_file.parent.mkdir(parents=True, exist_ok=True)
                                    temporary = cache_file.with_name(f"{cache_file.name}.{uuid.uuid4().hex}.tmp")
                                    temporary.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
                                    temporary.replace(cache_file)
                                except OSError:
                                    pass
                        self._send_json(200, payload)
                    finally:
                        if temp_path is not None:
                            temp_path.unlink(missing_ok=True)
                    return

                # --- Phase 2 & 3 ---
                if path == "/api/formalize":
                    # Compatibility shape for the browser workbench. The richer
                    # session API remains available under /start and /answer.
                    statement = str(body.get("statement", "")).strip()
                    session_id = body.get("session_id")
                    if session_id:
                        sfile = ctx.session_file(str(session_id))
                        if not sfile.exists():
                            self._send_json(404, {"error": f"Session `{session_id}` not found."})
                            return
                        session = ClarificationSession.load(sfile)
                        had_header_gap = any(
                            gap.category == "header_change_request" and gap.status == "open"
                            for gap in session.gaps
                        )
                        answers = body.get("clarifications") or {}
                        for gid, answer in answers.items():
                            apply_answer(session, str(gid), answer, env_resolver=ctx.env_resolver)
                    else:
                        if not statement:
                            self._send_json(400, {"error": "`statement` is required."})
                            return
                        sid = f"sess_{utc_now_iso()[:10].replace('-', '')}_{uuid.uuid4().hex[:6]}"
                        draft = parse_human_proof(statement, session_id=sid, backend=str(body.get("backend", ctx.default_llm_backend)), model=body.get("model"))
                        session = ClarificationSession(session_id=sid, draft_ir=draft)
                        refresh_gaps(session, env_resolver=ctx.env_resolver)

                    outcome: dict[str, Any] | None = None
                    blocking_gaps = session.blocking_open_gaps()
                    if not blocking_gaps:
                        req_project_dir = (
                            Path(str(body["project_dir"]).strip()).expanduser()
                            if body.get("project_dir") and str(body["project_dir"]).strip()
                            else ctx.default_project_dir
                        )
                        synthesize_skeleton(session)
                        _verify_skeleton_header(session, ctx.lean_backend, project_dir=req_project_dir)
                        if not session.blocking_open_gaps():
                            proof_path = ctx.out_root / "formalize" / f"{session.session_id}.proof.lean"
                            outcome = run_synthesis_and_repair(
                                session,
                                lean_backend=ctx.lean_backend,
                                env_resolver=ctx.env_resolver,
                                llm_backend=str(body.get("backend", ctx.default_llm_backend)),
                                model=body.get("model"),
                                project_dir=req_project_dir,
                                out_path=proof_path,
                                skip_verify=bool(session_id and had_header_gap),
                            )
                    open_gaps = [gap for gap in session.gaps if gap.status == "open"]
                    session.save(ctx.session_file(session.session_id))

                    gap_payload = [
                        {
                            "id": gap.id,
                            "category": gap.category,
                            "question": gap.question,
                            "trigger_text": gap.trigger_text,
                            "proposed_header": (
                                session.header_locks[gap.target_ref].header_code
                                if gap.category == "header_change_request"
                                and gap.target_ref in session.header_locks
                                else ""
                            ),
                            "choices": [
                                {"value": option.id, "label": option.label, "description": option.patch}
                                for option in gap.options
                            ],
                        }
                        for gap in open_gaps
                    ]
                    if open_gaps:
                        status = "needs_clarification"
                        verified = False
                        header_repair_required = any(
                            gap.category == "header_change_request"
                            for gap in open_gaps
                        )
                        lean_source = (
                            session.skeleton_code
                            if header_repair_required
                            else session.proof_code
                        )
                        last_verification = session.last_verification or {}
                        validation = {
                            "passed": False,
                            "diagnostics": (
                                last_verification.get("diagnostics", [])
                                if header_repair_required
                                else []
                            ),
                            "message": (
                                "Review the replacement header carefully; it will be re-verified "
                                "before proof synthesis."
                                if header_repair_required
                                else ""
                            ),
                        }
                    else:
                        verified = bool(outcome and outcome.get("completed"))
                        guardrail_blocked = bool(
                            outcome and outcome.get("reason") == "guardrail_violation"
                        )
                        status = (
                            "verified"
                            if verified
                            else "proof_generation_blocked"
                            if guardrail_blocked
                            else "validation_failed"
                        )
                        lean_source = session.proof_code
                        last_verification = session.last_verification or {}
                        diagnostics = (
                            [
                                {"severity": "error", "message": str(error)}
                                for error in outcome.get("errors", [])
                            ]
                            if guardrail_blocked and outcome
                            else last_verification.get("diagnostics", [])
                        )
                        validation = {
                            "passed": verified,
                            "diagnostics": diagnostics,
                            "message": "" if verified else str(
                                "Proof synthesis was blocked by safety checks."
                                if guardrail_blocked
                                else outcome.get("reason", "Proof synthesis or Lean verification failed.")
                                if outcome
                                else "Proof synthesis did not run."
                            ),
                        }
                        if not validation["diagnostics"] and outcome and outcome.get("errors"):
                            validation["diagnostics"] = [
                                {"severity": "error", "message": str(error)}
                                for error in outcome["errors"]
                            ]
                    self._send_json(
                        200,
                        {
                            "session_id": session.session_id,
                            "status": status,
                            "gaps": gap_payload,
                            "lean_source": lean_source,
                            "verified": verified,
                            "validation": validation,
                        },
                    )
                    return

                if path == "/api/formalize/start":
                    text = str(body.get("text", "")).strip()
                    if not text:
                        self._send_json(400, {"error": "`text` is required."})
                        return
                    backend = str(body.get("backend", ctx.default_llm_backend))
                    sid = f"sess_{utc_now_iso()[:10].replace('-', '')}_{uuid.uuid4().hex[:6]}"
                    draft = parse_human_proof(text, session_id=sid, backend=backend, model=body.get("model"))
                    session = ClarificationSession(session_id=sid, draft_ir=draft)
                    refresh_gaps(session, env_resolver=ctx.env_resolver, include_body_gaps=bool(body.get("full", False)))
                    if not session.blocking_open_gaps() and not body.get("skip_synthesize"):
                        req_project_dir = (
                            Path(str(body["project_dir"]).strip()).expanduser()
                            if body.get("project_dir") and str(body["project_dir"]).strip()
                            else ctx.default_project_dir
                        )
                        synthesize_skeleton(session)
                        if not body.get("skip_verify"):
                            _verify_skeleton_header(session, ctx.lean_backend, project_dir=req_project_dir)
                        else:
                            session.state = "HEADER_VERIFIED"
                    session.save(ctx.session_file(sid))
                    self._send_json(200, session.to_dict())
                    return

                m_ans = re.match(r"^/api/formalize/([^/]+)/answer$", path)
                if m_ans:
                    sid = m_ans.group(1)
                    sfile = ctx.session_file(sid)
                    if not sfile.exists():
                        self._send_json(404, {"error": f"Session `{sid}` not found."})
                        return
                    session = ClarificationSession.load(sfile)
                    answers = body.get("answers") or {}
                    include_body = bool(body.get("full", False))
                    for gid, ans in answers.items():
                        apply_answer(session, str(gid), ans, env_resolver=ctx.env_resolver, include_body_gaps=include_body)
                    if not session.blocking_open_gaps():
                        req_project_dir = (
                            Path(str(body["project_dir"]).strip()).expanduser()
                            if body.get("project_dir") and str(body["project_dir"]).strip()
                            else ctx.default_project_dir
                        )
                        synthesize_skeleton(session)
                        if not body.get("skip_verify"):
                            _verify_skeleton_header(session, ctx.lean_backend, project_dir=req_project_dir)
                        else:
                            session.state = "HEADER_VERIFIED"
                    session.save(sfile)
                    self._send_json(200, session.to_dict())
                    return

                m_syn = re.match(r"^/api/formalize/([^/]+)/synthesize$", path)
                if m_syn:
                    sid = m_syn.group(1)
                    sfile = ctx.session_file(sid)
                    if not sfile.exists():
                        self._send_json(404, {"error": f"Session `{sid}` not found."})
                        return
                    session = ClarificationSession.load(sfile)
                    if session.blocking_open_gaps():
                        self._send_json(409, {"error": "Blocking gaps remain open.", "session": session.to_dict()})
                        return
                    if not session.header_locks:
                        synthesize_skeleton(session)
                    req_project_dir = (
                        Path(str(body["project_dir"]).strip()).expanduser()
                        if body.get("project_dir") and str(body["project_dir"]).strip()
                        else ctx.default_project_dir
                    )
                    outcome = run_synthesis_and_repair(
                        session,
                        lean_backend=ctx.lean_backend,
                        env_resolver=ctx.env_resolver,
                        llm_backend=str(body.get("backend", ctx.default_llm_backend)),
                        model=body.get("model"),
                        project_dir=req_project_dir,
                        skip_verify=bool(body.get("skip_verify", False)),
                    )
                    session.save(sfile)
                    self._send_json(200, {"outcome": outcome, "session": session.to_dict()})
                    return

                # --- Phase 4 Sync ---
                if path == "/api/sync/init":
                    raw_pdir = body.get("project_dir") or (
                        str(ctx.default_project_dir) if ctx.default_project_dir is not None else None
                    )
                    ws = init_workspace(
                        lean_text=str(body.get("lean_text", "")),
                        human_text=str(body.get("human_text", "")),
                        workspace_id=body.get("workspace_id"),
                        project_dir=raw_pdir,
                        llm_backend=str(body.get("backend", ctx.default_llm_backend)),
                        model=body.get("model"),
                        profile=ctx.load_style(),
                    )
                    ws.save(ctx.workspace_file(ws.workspace_id))
                    self._send_json(200, ws.to_dict())
                    return

                m_edit = re.match(r"^/api/sync/([^/]+)/edit$", path)
                if m_edit:
                    wid = m_edit.group(1)
                    wfile = ctx.workspace_file(wid)
                    with ctx._sync_lock:
                        if not wfile.exists():
                            self._send_json(404, {"error": f"Workspace `{wid}` not found."})
                            return
                        ws = SyncWorkspace.load(wfile)
                        expected = body.get("expected_sync_version")
                        if expected is not None and int(expected) != ws.sync_version:
                            self._send_json(
                                409,
                                {
                                    "error": "Optimistic concurrency conflict: stale sync_version.",
                                    "current_sync_version": ws.sync_version,
                                },
                            )
                            return
                        side = str(body.get("side", ""))
                        text = str(body.get("text", ""))
                        backend = str(body.get("backend", ctx.default_llm_backend))
                        if side == "lean":
                            apply_lean_edit(
                                ws,
                                text,
                                llm_backend=backend,
                                model=body.get("model"),
                                profile=ctx.load_style(),
                                lean_backend=None if body.get("skip_verify") else ctx.lean_backend,
                            )
                        elif side == "human":
                            apply_human_edit(
                                ws,
                                text,
                                llm_backend=backend,
                                model=body.get("model"),
                                profile=ctx.load_style(),
                                env_resolver=ctx.env_resolver,
                                include_body_gaps=bool(body.get("include_body_gaps", False)),
                            )
                        else:
                            self._send_json(400, {"error": "`side` must be `'human'` or `'lean'`."})
                            return
                        ws.save(wfile)
                        payload = ws.to_dict()
                    self._send_json(200, payload)
                    return

                m_res = re.match(r"^/api/sync/([^/]+)/resolve$", path)
                if m_res:
                    wid = m_res.group(1)
                    wfile = ctx.workspace_file(wid)
                    with ctx._sync_lock:
                        if not wfile.exists():
                            self._send_json(404, {"error": f"Workspace `{wid}` not found."})
                            return
                        ws = SyncWorkspace.load(wfile)
                        if body.get("conflict_id"):
                            resolve_conflict(
                                ws,
                                str(body["conflict_id"]),
                                str(body.get("resolution", "keep_lean")),
                                manual_human=body.get("manual_human"),
                                manual_lean=body.get("manual_lean"),
                                llm_backend=str(body.get("backend", ctx.default_llm_backend)),
                                model=body.get("model"),
                                profile=ctx.load_style(),
                            )
                        elif body.get("gap_id"):
                            resolve_sync_gap(
                                ws,
                                str(body["gap_id"]),
                                body.get("answer", ""),
                                env_resolver=ctx.env_resolver,
                                include_body_gaps=bool(body.get("include_body_gaps", False)),
                            )
                        else:
                            self._send_json(400, {"error": "Provide either `conflict_id` or `gap_id`."})
                            return
                        ws.save(wfile)
                        payload = ws.to_dict()
                    self._send_json(200, payload)
                    return

                m_rb = re.match(r"^/api/sync/([^/]+)/rollback$", path)
                if m_rb:
                    wid = m_rb.group(1)
                    wfile = ctx.workspace_file(wid)
                    with ctx._sync_lock:
                        if not wfile.exists():
                            self._send_json(404, {"error": f"Workspace `{wid}` not found."})
                            return
                        ws = SyncWorkspace.load(wfile)
                        rollback_workspace(ws, int(body["target_sync_version"]))
                        ws.save(wfile)
                        payload = ws.to_dict()
                    self._send_json(200, payload)
                    return

                m_ss = re.match(r"^/api/sync/([^/]+)/style-suggestion$", path)
                if m_ss:
                    wid = m_ss.group(1)
                    wfile = ctx.workspace_file(wid)
                    with ctx._sync_lock:
                        if not wfile.exists():
                            self._send_json(404, {"error": f"Workspace `{wid}` not found."})
                            return
                        ws = SyncWorkspace.load(wfile)
                        sid = str(body.get("suggestion_id", ""))
                        action = str(body.get("action", "dismiss"))
                        sug = next((s for s in ws.style_suggestions if s.suggestion_id == sid), None)
                        if sug is None:
                            self._send_json(404, {"error": f"Style suggestion `{sid}` not found."})
                            return
                        if action == "accept":
                            profile = ctx.load_style()
                            apply_rule_override(profile, f"{sug.rule_key}={sug.suggested_value}")
                            save_profile(profile, ctx.style_path, root=ctx.out_root)
                            sug.status = "accepted"
                        else:
                            sug.status = "dismissed"
                        ws.save(wfile)
                        payload = {"workspace": ws.to_dict(), "style": asdict(ctx.load_style())}
                    self._send_json(200, payload)
                    return

                self._send_json(404, {"error": f"Unknown endpoint: POST {path}"})
            except SynthesisBlockedError as exc:
                self._send_json(409, {"error": str(exc)})
            except (KeyError, ValueError) as exc:
                self._send_json(400, {"error": str(exc)})
            except Exception as exc:
                if path == "/api/formalize":
                    traceback.print_exc()
                    self._send_json(500, {"error": "formalize_failed"})
                else:
                    self._send_json(500, {"error": str(exc)})

    return TranslatorHandler


def create_server(host: str = "127.0.0.1", port: int = 8765, ctx: AppContext | None = None) -> ThreadingHTTPServer:
    active_ctx = ctx or AppContext()
    return ThreadingHTTPServer((host, port), make_handler(active_ctx))


def main() -> int:
    parser = argparse.ArgumentParser(description="Local stdlib HTTP API server for Lean <-> Human Translator.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--out-root", type=Path, default=Path("output"))
    parser.add_argument("--style", type=Path, default=None)
    parser.add_argument("--env-index", type=Path, default=None)
    parser.add_argument(
        "--project-dir",
        type=Path,
        default=None,
        help="Default Lake/Mathlib project directory for verifying and extracting imports.",
    )
    parser.add_argument("--cold-lean", action="store_true", help="Use a one-off Lean process for every verification.")
    parser.add_argument("--no-extract-cache", action="store_true", help="Disable cached native Lean extraction results.")
    parser.add_argument("--backend", choices=("auto", "gemini", "openai", "none"), default="auto")
    args = parser.parse_args()

    ctx = AppContext(
        out_root=args.out_root,
        style_path=args.style,
        env_index_path=args.env_index,
        default_llm_backend=args.backend,
        default_project_dir=args.project_dir,
        cold_lean=args.cold_lean,
        no_extract_cache=args.no_extract_cache,
    )
    server = create_server(args.host, args.port, ctx)
    print(f"Listening on http://{args.host}:{args.port} (stdlib ThreadingHTTPServer)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if hasattr(ctx.lean_backend, "close"):
            ctx.lean_backend.close()
        if ctx.env_resolver is not None:
            ctx.env_resolver.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
