"""Cached Mathlib & local Lean 4 environment resolver using stdlib SQLite FTS5.

Supports:
  - Building/updating indexes from `EnvIndex.lean` JSONL dumps
  - Keying caches by Lean toolchain + `lake-manifest.json` hash
  - Exact, suffix, and FTS5 BM25 lexical lookup (zero third-party pip deps)
  - Optional pluggable embedding reranker hook
  - Ambiguity detection (`multiple_mathlib_matches`) when top matches are close
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import subprocess
import threading
from pathlib import Path
from typing import Any, Callable


_IDENT_SPLIT_RE = re.compile(r"[._]+|(?<=[a-z])(?=[A-Z])")
_TOKEN_RE = re.compile(r"[a-zA-Z0-9_']+")


def compute_cache_key(project_dir: Path, lean_toolchain: Path | None = None) -> str:
    """Compute a deterministic cache key from toolchain + `lake-manifest.json`."""
    h = hashlib.sha256()
    h.update(str(project_dir.resolve()).encode("utf-8"))
    for candidate in (
        lean_toolchain,
        project_dir / "lean-toolchain",
        project_dir / "lean-toolchain.txt",
        project_dir / "lake-manifest.json",
    ):
        if candidate is not None and candidate.exists():
            h.update(candidate.name.encode("utf-8"))
            h.update(candidate.read_bytes())
    return h.hexdigest()[:16]


def _split_ident_tokens(name: str) -> str:
    """Expand `Bornology.IsBounded` -> `Bornology Is Bounded bornology.isbounded` for FTS5."""
    parts = [p for p in _IDENT_SPLIT_RE.split(name) if p]
    return " ".join(parts + [name])


def _fts_query_from_phrase(phrase: str) -> str:
    tokens = [t for t in _TOKEN_RE.findall(phrase.lower()) if len(t) > 1]
    if not tokens:
        return ""
    # Prefix-match terms joined with OR so multi-word phrases recall partial hits,
    # letting BM25 rank documents matching more terms higher.
    return " OR ".join(f'"{t}"*' for t in tokens[:8])


class EnvResolver:
    """SQLite FTS5 declaration index and ambiguity-aware symbol resolver."""

    def __init__(
        self,
        db_path: Path | str = ":memory:",
        ambiguity_margin: float = 0.25,
        reranker: Callable[[str, list[dict[str, Any]]], list[dict[str, Any]]] | None = None,
    ) -> None:
        self.db_path = Path(db_path) if str(db_path) != ":memory:" else None
        self.ambiguity_margin = ambiguity_margin
        self.reranker = reranker
        self._lock = threading.RLock()
        if self.db_path is not None:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        else:
            self._conn = sqlite3.connect(":memory:", check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS declarations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                kind TEXT NOT NULL,
                module TEXT NOT NULL,
                signature TEXT NOT NULL,
                docstring TEXT NOT NULL,
                is_theorem INTEGER NOT NULL DEFAULT 0,
                is_simp INTEGER NOT NULL DEFAULT 0,
                source_scope TEXT NOT NULL DEFAULT 'library'
            );
            CREATE VIRTUAL TABLE IF NOT EXISTS declarations_fts USING fts5(
                name,
                name_tokens,
                signature,
                docstring,
                content='declarations',
                content_rowid='id'
            );
            CREATE INDEX IF NOT EXISTS idx_decl_module ON declarations(module);
            CREATE INDEX IF NOT EXISTS idx_decl_scope ON declarations(source_scope);
            """
        )
        self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def count(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) FROM declarations").fetchone()
            return int(row[0]) if row else 0

    def upsert_entries(self, entries: list[dict[str, Any]], source_scope: str = "library") -> int:
        with self._lock:
            return self._upsert_entries(entries, source_scope)

    def _upsert_entries(self, entries: list[dict[str, Any]], source_scope: str) -> int:
        """Insert or replace declaration records and sync the FTS5 index."""
        inserted = 0
        cur = self._conn.cursor()
        for e in entries:
            name = str(e.get("name", "")).strip()
            if not name:
                continue
            kind = str(e.get("kind", "def"))
            module = str(e.get("module", ""))
            sig = str(e.get("signature", ""))
            doc = str(e.get("docstring", ""))
            is_thm = 1 if e.get("is_theorem") or kind == "theorem" else 0
            is_simp = 1 if e.get("is_simp") else 0

            existing = cur.execute("SELECT id, name, signature, docstring FROM declarations WHERE name = ?", (name,)).fetchone()
            if existing is not None:
                row_id = int(existing["id"])
                cur.execute(
                    "INSERT INTO declarations_fts(declarations_fts, rowid, name, name_tokens, signature, docstring) "
                    "VALUES('delete', ?, ?, ?, ?, ?)",
                    (row_id, existing["name"], _split_ident_tokens(existing["name"]), existing["signature"], existing["docstring"]),
                )
                cur.execute(
                    "UPDATE declarations SET kind=?, module=?, signature=?, docstring=?, is_theorem=?, is_simp=?, source_scope=? WHERE id=?",
                    (kind, module, sig, doc, is_thm, is_simp, source_scope, row_id),
                )
            else:
                cur.execute(
                    "INSERT INTO declarations(name, kind, module, signature, docstring, is_theorem, is_simp, source_scope) "
                    "VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
                    (name, kind, module, sig, doc, is_thm, is_simp, source_scope),
                )
                row_id = int(cur.lastrowid)

            cur.execute(
                "INSERT INTO declarations_fts(rowid, name, name_tokens, signature, docstring) VALUES(?, ?, ?, ?, ?)",
                (row_id, name, _split_ident_tokens(name), sig, doc),
            )
            inserted += 1
        self._conn.commit()
        return inserted

    def ingest_jsonl(self, jsonl_path: Path, source_scope: str = "library") -> int:
        """Load JSONL emitted by `EnvIndex.lean` into this SQLite index."""
        batch: list[dict[str, Any]] = []
        for line in jsonl_path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            try:
                batch.append(json.loads(stripped))
            except json.JSONDecodeError:
                continue
        return self.upsert_entries(batch, source_scope=source_scope)

    def build_from_env_index_bin(
        self,
        env_index_bin: Path,
        project_dir: Path,
        modules: list[str] | None = None,
        lean_file: Path | None = None,
        local_only: bool = False,
        out_jsonl: Path | None = None,
        timeout: int = 300,
    ) -> int:
        """Run compiled `env_index` executable inside `project_dir` and ingest its output."""
        if lean_file is not None:
            flag = "--local" if local_only else "--file"
            cmd = ["lake", "env", str(env_index_bin.resolve()), flag, str(lean_file.resolve())]
        elif modules:
            cmd = ["lake", "env", str(env_index_bin.resolve()), *modules]
        else:
            raise ValueError("Provide either `lean_file` or a non-empty `modules` list.")

        proc = subprocess.run(
            cmd,
            cwd=str(project_dir.resolve()),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"env_index failed (exit {proc.returncode}): {proc.stderr.strip() or proc.stdout.strip()}"
            )
        if out_jsonl is not None:
            out_jsonl.parent.mkdir(parents=True, exist_ok=True)
            out_jsonl.write_text(proc.stdout, encoding="utf-8")
        entries = []
        for line in proc.stdout.splitlines():
            s = line.strip()
            if s.startswith("{"):
                try:
                    entries.append(json.loads(s))
                except json.JSONDecodeError:
                    continue
        return self.upsert_entries(entries, source_scope="local" if local_only else "library")

    def search(
        self,
        query: str,
        limit: int = 8,
        kind_filter: str | None = None,
    ) -> list[dict[str, Any]]:
        with self._lock:
            if self.count() == 0:
                return []
            return self._search(query, limit, kind_filter)

    def _search(
        self,
        query: str,
        limit: int,
        kind_filter: str | None,
    ) -> list[dict[str, Any]]:
        """Return ranked declarations matching `query` with normalized `score`."""
        q = query.strip()
        if not q:
            return []

        results: dict[str, dict[str, Any]] = {}

        # 1. Exact & suffix match (highest priority).
        exact_rows = self._conn.execute(
            "SELECT * FROM declarations WHERE lower(name) = lower(?) OR lower(name) LIKE lower(?) LIMIT ?",
            (q, f"%.{q}", limit),
        ).fetchall()
        for row in exact_rows:
            is_exact = row["name"].lower() == q.lower()
            if kind_filter and row["kind"] != kind_filter:
                continue
            results[row["name"]] = {
                "name": row["name"],
                "kind": row["kind"],
                "module": row["module"],
                "signature": row["signature"],
                "docstring": row["docstring"],
                "is_theorem": bool(row["is_theorem"]),
                "source_scope": row["source_scope"],
                "score": 100.0 if is_exact else 50.0,
                "match_type": "exact" if is_exact else "suffix",
            }

        # 2. FTS5 BM25 lexical search (note: SQLite bm25() is smaller-is-better, so negate it).
        fts_q = _fts_query_from_phrase(q)
        if fts_q:
            try:
                rows = self._conn.execute(
                    """
                    SELECT d.*, bm25(declarations_fts, 4.0, 3.0, 1.5, 1.0) AS raw_bm25
                    FROM declarations_fts
                    JOIN declarations d ON d.id = declarations_fts.rowid
                    WHERE declarations_fts MATCH ?
                    ORDER BY raw_bm25
                    LIMIT ?
                    """,
                    (fts_q, limit * 3),
                ).fetchall()
            except sqlite3.OperationalError:
                rows = []

            for row in rows:
                if kind_filter and row["kind"] != kind_filter:
                    continue
                score = float(-row["raw_bm25"])
                # Slight boost for local project definitions over generic library symbols.
                if row["source_scope"] == "local":
                    score += 0.5
                prev = results.get(row["name"])
                if prev is None or score > prev["score"]:
                    results[row["name"]] = {
                        "name": row["name"],
                        "kind": row["kind"],
                        "module": row["module"],
                        "signature": row["signature"],
                        "docstring": row["docstring"],
                        "is_theorem": bool(row["is_theorem"]),
                        "source_scope": row["source_scope"],
                        "score": score,
                        "match_type": "bm25",
                    }

        ranked = sorted(results.values(), key=lambda r: (-r["score"], r["name"]))[:limit]
        if self.reranker is not None and ranked:
            ranked = self.reranker(q, ranked)[:limit]
        return ranked

    def resolve_phrase(self, phrase: str, limit: int = 5, kind_filter: str | None = None) -> dict[str, Any]:
        """Resolve a natural-language phrase with strict no-silent-guessing ambiguity detection."""
        candidates = self.search(phrase, limit=limit, kind_filter=kind_filter)
        if not candidates:
            return {"status": "unresolved", "best_name": None, "candidates": []}

        if candidates[0].get("match_type") == "exact":
            return {
                "status": "resolved",
                "best_name": candidates[0]["name"],
                "candidates": candidates,
            }

        if len(candidates) == 1:
            return {
                "status": "resolved",
                "best_name": candidates[0]["name"],
                "candidates": candidates,
            }

        top1 = float(candidates[0]["score"])
        top2 = float(candidates[1]["score"])
        # If top-2 are close (or from distinct modules with comparable BM25 score),
        # force user choice instead of silently guessing.
        rel_gap = (top1 - top2) / max(abs(top1), 1e-6)
        distinct_modules = candidates[0].get("module") != candidates[1].get("module")
        effective_margin = max(self.ambiguity_margin, 0.35) if distinct_modules else self.ambiguity_margin
        if rel_gap < effective_margin:
            return {
                "status": "ambiguous",
                "best_name": None,
                "candidates": candidates,
            }

        return {
            "status": "resolved",
            "best_name": candidates[0]["name"],
            "candidates": candidates,
        }
