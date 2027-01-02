"""Shared data contracts and hashing helpers for Phase 4 bidirectional sync."""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from draft_ir import TextSpan, utc_now_iso


SYNC_SCHEMA_VERSION = "1.0"

LINK_STATUSES = (
    "synced",
    "human_dirty",
    "lean_dirty",
    "awaiting_clarification",
    "conflict",
    "verification_failed",
)

ALERT_CODES = (
    "sorry_introduced",
    "custom_axiom_introduced",
    "header_weakened",
    "stale_resolution",
    "conflict_detected",
    "verification_error",
)

_LEAN_BLOCK_COMMENT_RE = re.compile(r"/-.*?-/", re.DOTALL)
_LEAN_LINE_COMMENT_RE = re.compile(r"--[^\n]*")
_WS_RE = re.compile(r"\s+")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonicalize_lean(text: str) -> str:
    """Strip comments and normalize whitespace for cosmetic-vs-semantic diffing."""
    cleaned = _LEAN_BLOCK_COMMENT_RE.sub(" ", text)
    cleaned = _LEAN_LINE_COMMENT_RE.sub(" ", cleaned)
    return _WS_RE.sub(" ", cleaned).strip()


def canonicalize_human(text: str) -> str:
    """Normalize whitespace and trailing punctuation noise for human block hashing."""
    return _WS_RE.sub(" ", text).strip()


def hash_lean_semantic(text: str) -> str:
    return sha256_text(canonicalize_lean(text))


def hash_human_semantic(text: str) -> str:
    return sha256_text(canonicalize_human(text))


@dataclass
class StepLink:
    human_step_id: str
    lean_step_id: str
    human_span: TextSpan = field(default_factory=TextSpan)
    lean_span: TextSpan = field(default_factory=TextSpan)
    status: str = "synced"


@dataclass
class SyncLink:
    link_id: str
    theorem_name: str
    human_node_id: str
    lean_node_id: str
    human_span: TextSpan = field(default_factory=TextSpan)
    lean_span: TextSpan = field(default_factory=TextSpan)
    base_human_hash: str = ""
    base_lean_hash: str = ""
    base_header_hash: str = ""
    status: str = "synced"
    step_links: list[StepLink] = field(default_factory=list)
    last_synced_at: str = field(default_factory=utc_now_iso)


@dataclass
class SyncConflict:
    conflict_id: str
    link_id: str
    theorem_name: str
    base_human_block: str
    human_block: str
    base_lean_block: str
    lean_block: str
    status: str = "open"  # "open" | "resolved"
    resolution: str | None = None  # "keep_human" | "keep_lean" | "merge_manual"
    resolved_at: str | None = None


@dataclass
class SyncAlert:
    alert_id: str
    code: str
    severity: str  # "warning" | "error" | "info"
    theorem_name: str | None
    message: str
    created_at: str = field(default_factory=utc_now_iso)


@dataclass
class StyleSuggestion:
    suggestion_id: str
    rule_key: str  # e.g. "phrasing.introduce_variable" or "layout"
    current_value: str
    suggested_value: str
    evidence: str
    status: str = "pending"  # "pending" | "accepted" | "dismissed"


@dataclass
class WorkspaceSnapshot:
    sync_version: int
    human_text: str
    lean_text: str
    links: list[dict[str, Any]]
    reason: str
    created_at: str = field(default_factory=utc_now_iso)


@dataclass
class SyncMetrics:
    llm_calls_last_sync: int = 0
    lean_checks_last_sync: int = 0
    theorems_skipped: int = 0
    theorems_updated: int = 0
    last_sync_elapsed_s: float = 0.0


@dataclass
class SyncWorkspace:
    workspace_id: str
    schema_version: str = SYNC_SCHEMA_VERSION
    sync_version: int = 1
    status: str = "synced"
    project_dir: str | None = None
    human_source_format: str = "markdown_latex"
    human_text: str = ""
    lean_text: str = ""
    base_human_text: str = ""
    base_lean_text: str = ""
    links: list[SyncLink] = field(default_factory=list)
    conflicts: list[SyncConflict] = field(default_factory=list)
    alerts: list[SyncAlert] = field(default_factory=list)
    cached_ir: dict[str, Any] = field(default_factory=dict)
    cached_lowered_by_thm: dict[str, dict[str, Any]] = field(default_factory=dict)
    cached_refined_by_thm: dict[str, dict[str, Any]] = field(default_factory=dict)
    clarification_session: dict[str, Any] = field(default_factory=dict)
    style_suggestions: list[StyleSuggestion] = field(default_factory=list)
    snapshots: list[WorkspaceSnapshot] = field(default_factory=list)
    metrics: SyncMetrics = field(default_factory=SyncMetrics)
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def save(self, path: Path) -> Path:
        self.updated_at = utc_now_iso()
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.to_dict(), indent=2, ensure_ascii=False) + "\n"
        tmp = path.with_name(f".{path.name}.{os.getpid()}.{id(self)}.tmp")
        try:
            tmp.write_text(payload, encoding="utf-8")
            tmp.replace(path)
        finally:
            if tmp.exists():
                tmp.unlink(missing_ok=True)
        return path

    @classmethod
    def load(cls, path: Path) -> SyncWorkspace:
        return workspace_from_dict(json.loads(path.read_text(encoding="utf-8")))


def _step_link_from_dict(raw: dict[str, Any]) -> StepLink:
    return StepLink(
        human_step_id=str(raw.get("human_step_id", "")),
        lean_step_id=str(raw.get("lean_step_id", "")),
        human_span=TextSpan.from_dict(raw.get("human_span")),
        lean_span=TextSpan.from_dict(raw.get("lean_span")),
        status=str(raw.get("status", "synced")),
    )


def _sync_link_from_dict(raw: dict[str, Any]) -> SyncLink:
    return SyncLink(
        link_id=str(raw.get("link_id", "")),
        theorem_name=str(raw.get("theorem_name", "")),
        human_node_id=str(raw.get("human_node_id", "")),
        lean_node_id=str(raw.get("lean_node_id", "")),
        human_span=TextSpan.from_dict(raw.get("human_span")),
        lean_span=TextSpan.from_dict(raw.get("lean_span")),
        base_human_hash=str(raw.get("base_human_hash", "")),
        base_lean_hash=str(raw.get("base_lean_hash", "")),
        base_header_hash=str(raw.get("base_header_hash", "")),
        status=str(raw.get("status", "synced")),
        step_links=[_step_link_from_dict(s) for s in raw.get("step_links", []) if isinstance(s, dict)],
        last_synced_at=str(raw.get("last_synced_at", utc_now_iso())),
    )


def workspace_from_dict(raw: dict[str, Any]) -> SyncWorkspace:
    m_raw = raw.get("metrics") or {}
    return SyncWorkspace(
        workspace_id=str(raw.get("workspace_id", "")),
        schema_version=str(raw.get("schema_version", SYNC_SCHEMA_VERSION)),
        sync_version=int(raw.get("sync_version", 1)),
        status=str(raw.get("status", "synced")),
        project_dir=raw.get("project_dir"),
        human_source_format=str(raw.get("human_source_format", "markdown_latex")),
        human_text=str(raw.get("human_text", "")),
        lean_text=str(raw.get("lean_text", "")),
        base_human_text=str(raw.get("base_human_text", "")),
        base_lean_text=str(raw.get("base_lean_text", "")),
        links=[_sync_link_from_dict(l) for l in raw.get("links", []) if isinstance(l, dict)],
        conflicts=[
            SyncConflict(
                conflict_id=str(c.get("conflict_id", "")),
                link_id=str(c.get("link_id", "")),
                theorem_name=str(c.get("theorem_name", "")),
                base_human_block=str(c.get("base_human_block", "")),
                human_block=str(c.get("human_block", "")),
                base_lean_block=str(c.get("base_lean_block", "")),
                lean_block=str(c.get("lean_block", "")),
                status=str(c.get("status", "open")),
                resolution=c.get("resolution"),
                resolved_at=c.get("resolved_at"),
            )
            for c in raw.get("conflicts", [])
            if isinstance(c, dict)
        ],
        alerts=[
            SyncAlert(
                alert_id=str(a.get("alert_id", "")),
                code=str(a.get("code", "")),
                severity=str(a.get("severity", "warning")),
                theorem_name=a.get("theorem_name"),
                message=str(a.get("message", "")),
                created_at=str(a.get("created_at", utc_now_iso())),
            )
            for a in raw.get("alerts", [])
            if isinstance(a, dict)
        ],
        cached_ir=dict(raw.get("cached_ir") or {}),
        cached_lowered_by_thm=dict(raw.get("cached_lowered_by_thm") or {}),
        cached_refined_by_thm=dict(raw.get("cached_refined_by_thm") or {}),
        clarification_session=dict(raw.get("clarification_session") or {}),
        style_suggestions=[
            StyleSuggestion(
                suggestion_id=str(s.get("suggestion_id", "")),
                rule_key=str(s.get("rule_key", "")),
                current_value=str(s.get("current_value", "")),
                suggested_value=str(s.get("suggested_value", "")),
                evidence=str(s.get("evidence", "")),
                status=str(s.get("status", "pending")),
            )
            for s in raw.get("style_suggestions", [])
            if isinstance(s, dict)
        ],
        snapshots=[
            WorkspaceSnapshot(
                sync_version=int(sn.get("sync_version", 1)),
                human_text=str(sn.get("human_text", "")),
                lean_text=str(sn.get("lean_text", "")),
                links=list(sn.get("links", [])),
                reason=str(sn.get("reason", "")),
                created_at=str(sn.get("created_at", utc_now_iso())),
            )
            for sn in raw.get("snapshots", [])
            if isinstance(sn, dict)
        ],
        metrics=SyncMetrics(
            llm_calls_last_sync=int(m_raw.get("llm_calls_last_sync", 0)),
            lean_checks_last_sync=int(m_raw.get("lean_checks_last_sync", 0)),
            theorems_skipped=int(m_raw.get("theorems_skipped", 0)),
            theorems_updated=int(m_raw.get("theorems_updated", 0)),
            last_sync_elapsed_s=float(m_raw.get("last_sync_elapsed_s", 0.0)),
        ),
        created_at=str(raw.get("created_at", utc_now_iso())),
        updated_at=str(raw.get("updated_at", utc_now_iso())),
    )
