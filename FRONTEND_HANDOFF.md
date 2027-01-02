# Frontend Developer Handoff — Bidirectional Lean 4 ↔ Human Proof Translator

This guide gives you everything needed to build the web app (or VS Code extension UI) on top of the Phase 1–3 backend without needing to inspect Lean internals.

Currently the backend exposes **both** stable CLI commands and a zero-dependency stdlib HTTP API server (`lean_extractor/src/server.py`). Start the server locally with:

```bash
python3 lean_extractor/src/server.py --host 127.0.0.1 --port 8765 --backend openai
```

---

## 1. Two Workflows & Recommended UI Layout

Aligned with `lean_proof_translator_outline.md`:

- **Left sidebar:** Browsing history / saved sessions (`output/sessions/*.json` & `output/refined/*.json`) + **Style Profile** quick-editor drawer.
- **Main workspace:**
  - **Mode A — Lean 4 → Human Proof (Phase 1):**
    - Left pane: Rendered English proof (`concise` / `standard` / `annotated`) with clickable/hoverable spans linked by `ir_refs`.
    - Right pane: Lean 4 source viewer highlighting the active `span`, plus a compact tactic-state box (`goals_before` → `goals_after`).
  - **Mode B — Human Proof / LaTeX → Lean 4 (Phases 2 & 3):**
    - Left pane: Editable **Human Proof** (Markdown/LaTeX or plain English) with inline highlights mapped from `gap.span` and `trace_map`.
    - Right pane: **Clarifications / Missing Info** panel while `state === "AWAITING_USER_CLARIFICATION"`.
    - **Code Synthesizer:** After blocking gaps are resolved, offer **Generate Lean Proof** to run Phase 3 body synthesis, Lean verification, and bounded mechanical repair. Keep the locked theorem header visible while the body is generated.
    - **Transition after confirmation:** Once the header verifies (`HEADER_VERIFIED`), collapse the clarification panel into an expander and show the Lean skeleton. After Code Synthesizer succeeds (`COMPLETE`), show the complete `.proof.lean` file in the code editor.

---

## 2. How to Call the Backend

### 2.1 Phase 1: Lean 4 → Human Proof (`cli.py`)

```bash
python3 lean_extractor/src/cli.py <path/to/File.lean> \
  --mode standard \
  --backend openai \
  --out-root output
```

- **Exit codes:** `0` = validator passed, `1` = error or validator failed.
- **Outputs read by frontend:**
  - `output/ir/<stem>.ir.json`
  - `output/refined/<stem>.<mode>.json`
  - `output/style/profile.json`
  - `output/validation/<stem>.validation.json`
- **Fast style/mode change:** When the user edits the Style Profile or switches between `concise`/`standard`/`annotated`, you do **not** need to re-run Lean extraction — call `refiner.py` directly on the cached `.lowered.json`:
  ```bash
  python3 lean_extractor/src/refiner.py output/lowered/<stem>.lowered.json \
    --mode concise \
    --backend openai
  ```
  The browser receives refined prose by default from `/api/translate`; do not add a separate refine toggle. When the browser's mode or style profile changes after extraction, it calls `POST /api/refine` with the cached `lowered` object and replaces the displayed prose and validation result.

### 2.2 Phase 2 & 3: Human Proof / LaTeX → Lean 4 (`formalize_cli.py`)

Always pass `--no-interactive` when calling from a backend server so the CLI never blocks waiting on `stdin`.

**Start a new session:**
```bash
# Phase 2 (skeleton only — header verified with `sorry` body)
python3 lean_extractor/src/formalize_cli.py <input.tex> \
  --no-interactive \
  --backend openai \
  --lean-backend lsp \
  --out-root output

# Phase 3 (full proof body synthesis + repair loop)
python3 lean_extractor/src/formalize_cli.py <input.tex> \
  --full \
  --no-interactive \
  --backend openai \
  --lean-backend lsp \
  --env-index output/env_index/project.sqlite \
  --project-dir /path/to/lake_project \
  --out-root output
```

*(You can also pass `--text "For all x, y, x + y = y + x."` instead of a file path.)*

**Resume a session after the user answers clarification prompts:**
```bash
python3 lean_extractor/src/formalize_cli.py \
  --resume <session_id> \
  --answers <answers.json> \
  --no-interactive \
  --backend openai \
  --lean-backend lsp \
  --out-root output
```

Add `--full` on resume if you want Phase 3 proof body synthesis right after the header is verified.

The **Code Synthesizer** is exposed to the UI through `POST /api/formalize/{id}/synthesize` (see the endpoint table below). Enable the action only when no blocking gaps are open. Show `BODY_SYNTHESIS`, `BODY_VERIFICATION`, and `AUTO_REPAIRING` as progress states, then render `proof_code` on `COMPLETE` or the diagnostics on failure. The server writes successful full proofs to `output/formalize/<session_id>.proof.lean`.

**Exit codes (important for UI state):**

| Exit Code | Meaning | Frontend Action |
| :---: | :--- | :--- |
| `0` | `HEADER_VERIFIED` or `COMPLETE` | Collapse Clarifications panel; show `skeleton_code` or `proof_code`. |
| `3` | `AWAITING_USER_CLARIFICATION` | Read `output/sessions/<session_id>.json` and render open `blocking` gaps. |
| `1` | `FAILED` or tool error | Show `stderr` / `last_verification.diagnostics[]` error banner. |

---

## 3. Session State Machine (Phases 2 & 3)

The `state` field in `output/sessions/<session_id>.json` moves through:

```text
PARSING
  → GAP_DETECTION
  → AWAITING_USER_CLARIFICATION   (loops back to GAP_DETECTION after each answer!)
  → HEADER_SYNTHESIS
  → HEADER_VERIFICATION
  → HEADER_VERIFIED               (Phase 2 done; skeleton_code ready)
  → BODY_SYNTHESIS                (Phase 3)
  → BODY_VERIFICATION             (Phase 3)
  → AUTO_REPAIRING                (Phase 3, mechanical errors only)
  → COMPLETE                      (proof_code verified)
  → FAILED
```

> **Note:** Answering one gap can trigger a **secondary gap** (e.g., choosing `Nat` for `a - b = a` automatically spawns an `implicit_hypothesis` prompt asking about truncating `Nat.sub` vs. adding `b ≤ a`). Always re-read `session.gaps` after resuming — never assume a single round finishes clarifications!

---

## 4. Exact JSON Contracts

### 4.1 `ClarificationSession` (`output/sessions/<session_id>.json`)

```json
{
  "session_id": "sess_20261226_ab12cd",
  "state": "AWAITING_USER_CLARIFICATION",
  "draft_ir": {
    "schema_version": "1.0",
    "session_id": "sess_20261226_ab12cd",
    "source_format": "markdown_latex",
    "source_text": "For all $x, y$, $x + y = y + x$.",
    "imports": [],
    "opens": [],
    "theorems": [
      {
        "id": "draft_thm_1",
        "suggested_name": "add_comm_draft",
        "span": { "start_line": 1, "start_col": 0, "end_line": 1, "end_col": 32 },
        "parameters": [
          {
            "id": "param_1",
            "name": "x",
            "role": "variable",
            "binder_kind": "explicit",
            "type_expr": null,
            "type_source": "gap",
            "span": { "start_line": 1, "start_col": 9, "end_line": 1, "end_col": 10 }
          }
        ],
        "hypotheses": [],
        "typeclasses": [],
        "definitions_referenced": [],
        "goal_expr_raw": "x + y = y + x",
        "goal_expr_lean": "x + y = y + x",
        "quantifiers": [{ "kind": "forall", "vars": ["x", "y"], "span": {} }],
        "steps": [],
        "open_gap_ids": ["gap_1"]
      }
    ]
  },
  "gaps": [
    {
      "id": "gap_1",
      "category": "missing_type",
      "severity": "blocking",
      "status": "open",
      "origin": "deterministic_checker",
      "target_ref": "draft_thm_1.params:param_1,param_2",
      "trigger_text": "x + y = y + x",
      "question": "Specify the type/domain for `x, y`.",
      "span": { "start_line": 1, "start_col": 9, "end_line": 1, "start_col": 10 },
      "options": [
        { "id": "nat", "label": "Natural numbers (`ℕ`)", "patch": { "type_expr": "Nat" } },
        { "id": "int", "label": "Integers (`ℤ`)", "patch": { "type_expr": "Int" } },
        { "id": "real", "label": "Real numbers (`ℝ`, requires Mathlib)", "patch": { "type_expr": "ℝ", "import": "Mathlib.Data.Real.Basic" } },
        { "id": "generic_add_comm", "label": "Generic type `[AddCommSemigroup α]`", "patch": { "type_expr": "α", "typeclass": "[AddCommSemigroup α]" } }
      ],
      "allow_free_text": true,
      "resolution": null,
      "dedup_key": "draft_thm_1:missing_type:x,y"
    }
  ],
  "resolution_history": [],
  "header_locks": {
    "draft_thm_1": {
      "theorem_id": "draft_thm_1",
      "name": "add_comm_draft",
      "binders": [{ "name": "x", "type": "Nat", "binder_info": "explicit" }],
      "elaborated_type": "x + y = y + x",
      "conclusion": "x + y = y + x",
      "header_code": "theorem add_comm_draft (x y : Nat) : x + y = y + x",
      "sha256": "..."
    }
  },
  "header_overrides": {},
  "approved_sorry_steps": [],
  "approved_axioms": [],
  "skeleton_path": "output/formalize/sess_20261226_ab12cd.skeleton.lean",
  "skeleton_code": "...",
  "proof_path": null,
  "proof_code": "",
  "trace_map": [
    {
      "human_ref": "draft_thm_1",
      "human_span": { "start_line": 1, "start_col": 0, "end_line": 1, "end_col": 32 },
      "lean_ref": "draft_thm_1.header",
      "lean_span": { "start_line": 1, "start_col": 0, "end_line": 1, "end_col": 50 }
    }
  ],
  "repair_attempts": [],
  "last_verification": {
    "stage": "header",
    "success": true,
    "has_errors": false,
    "has_sorry": true,
    "backend": "lsp",
    "elapsed_s": 0.42,
    "diagnostics": [
      { "severity": "warning", "line": 3, "col": 2, "message": "declaration uses 'sorry'" }
    ]
  },
  "error_message": null,
  "created_at": "2026-12-26T12:00:00+00:00",
  "updated_at": "2026-12-26T12:00:05+00:00"
}
```

### 4.2 Gap Categories (`gap.category`)

Display a clear badge/icon for each:

| Category | Meaning | Typical UI Control |
| :--- | :--- | :--- |
| `missing_type` | Variable has no explicit type (or was free in the statement) | Option buttons + free-text type input |
| `implicit_hypothesis` | Division / `sqrt` / `log` / `ℕ` subtraction missing domain condition | Option buttons + custom hypothesis input |
| `ambiguous_definition` | Term like *bounded sequence*, *group of order n*, *prime*, *increasing* | Radio/option cards |
| `multiple_mathlib_matches` | Multiple Lean declarations matched closely in `env_resolver` | Ranked candidate picker showing signatures |
| `unjustified_step` | Hand-waved/uncited step or unsolved goal after repair retries | Supply lemma/hint, mark `sorry`, or add `axiom` |
| `semantic_verification_error` | Lean compiler reported a semantic error (type mismatch, missing instance) | Show diagnostic + free-text edit/answer |
| `header_change_request` | Lean rejected a locked theorem header or the repair loop detected a header-lock violation | Show the Lean diagnostics and an editable draft seeded with the generated header. The user may explicitly apply it as-is or edit it; verify it with Lean before synthesizing the proof body. Never accept free-text clarification as a header replacement. |

If proof synthesis is stopped by a safety guardrail (for example, unapproved `sorry`/`admit` placeholders), return `proof_generation_blocked` with the guardrail diagnostics. Do not present a header-replacement prompt unless the header itself violated its lock.

### 4.3 `answers.json` Format (Frontend → Backend)

Map `gap_id` → either an option `id` string, free-text string, or structured resolution object:

```json
{
  "gap_1": "nat",
  "gap_2": "add_le",
  "gap_3": { "kind": "allow_sorry", "target_step_id": "draft_thm_1.s1" },
  "gap_4": { "kind": "supply_lemma", "lemma_text": "Nat.add_comm" },
  "gap_6": { "kind": "replace_header", "header_code": "theorem add_comm (x y : Nat) : x + y = y + x" },
  "gap_5": {
    "kind": "add_axiom",
    "axiom_name": "my_assumed_fact",
    "axiom_type": "∀ (n : Nat), n = n"
  }
}
```

### 4.4 Phase 1 Contracts (Summary)

- **Proof IR (`output/ir/<stem>.ir.json`):** `theorems[]` now includes structured `hypotheses[]` (`{ name, type, binder_info }`) and `conclusion` alongside `id`, `name`, `type`, `span`, `axioms_used`, `has_sorry`, `has_custom_axioms`, and nested `steps[]`.
- **Refined Output (`output/refined/<stem>.<mode>.json`):** Contains `mode`, `used_fallback`, `refined.theorems[].blocks[]` (`{ text, ir_refs }`), and `validation` (`passed`, `error_count`, `warning_count`, `violations[]`).
  - **New validator error codes to render clearly if `used_fallback === true`:**
    - `missing_theorem` — LLM dropped a theorem from the IR (e.g., term-mode proof).
    - `hallucinated_tactic` — LLM claimed a tactic (`induction`, `reflexivity`, `contradiction`) not present in the IR.
- **Style Profile (`output/style/profile.json`):**
  - `exposition_order`: `"match_lean"` | `"forward"` | `"backward"`
  - `layout`: `"flowing_paragraphs"` | `"numbered_steps"` | `"structured_bullets"`
  - `lemma_signposting`: `"explicit"` | `"minimal"`
  - `base_case_style`: `"explicit_label"` | `"inline"`
  - `phrasing`: key-value map of preferred English phrases
  - `custom_notes`: `string[]`

---

## 5. Non-Negotiable UI Guardrails

1. **Never hide `sorry`, `admit`, or custom axioms:** Always show a persistent warning banner whenever:
   - `has_sorry === true` or `approved_sorry_steps.length > 0`
   - `has_custom_axioms === true` or `approved_axioms.length > 0`
   - `last_verification.has_sorry === true` (always expected in Phase 2 skeletons — label it clearly as a **skeleton with `sorry` body**).
2. **Always surface `used_fallback === true`:** Show a visible banner explaining that deterministic fallback prose is displayed instead of LLM-smoothed prose.
3. **Never auto-answer blocking gaps:** Keep the Synthesize / Verify button disabled while `gaps.some(g => g.status === "open" && g.severity === "blocking")`.
4. **Show locked headers cleanly:** Display `header_locks[thm_id].header_code` so the user can confirm their verified statement never changed during Phase 3 proof repair.
5. **Require explicit replacement-header approval:** For `header_change_request`, show the generated header as an editable draft. Only use a changed header after the user approves it and Lean verifies the replacement.

---

## 6. Live HTTP API Server (`lean_extractor/src/server.py`)

Implemented using Python stdlib `http.server.ThreadingHTTPServer` (zero pip dependencies, CORS enabled):

| Method | Endpoint | Backend Action |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Server health check |
| `POST` | `/api/translate` | Phase 1 `Lean → Human` |
| `POST` | `/api/refine` | Re-render mode/style without re-running Lean |
| `GET/PUT` | `/api/style` | Read/write `output/style/profile.json` |
| `POST` | `/api/formalize/start` | Phase 2/3 start session |
| `POST` | `/api/formalize/{id}/answer` | Answer gaps & re-check |
| `POST` | `/api/formalize/{id}/synthesize` | **Code Synthesizer:** Phase 3 Lean body synthesis, verification, and repair |
| `GET` | `/api/env/search?q=...&kind=theorem` | Ranked declaration/lemma suggestions; `kind` optionally filters results |
| `POST` | `/api/sync/init` | Create linked `SyncWorkspace` (`output/sync/<id>.json`) |
| `GET` | `/api/sync/{id}` | Fetch workspace, links, conflicts, alerts, `style_suggestions[]`, metrics |
| `GET` | `/api/sync/{id}/roundtrip` | Run `roundtrip_check` (disclosure & link alignment audit) |
| `POST` | `/api/sync/{id}/edit` | Body: `{ side: "human" \| "lean", text, expected_sync_version }` (returns **409** on stale version) |
| `POST` | `/api/sync/{id}/resolve` | Resolve either `{ conflict_id, resolution: "keep_human" \| "keep_lean" \| "merge_manual" }` or `{ gap_id, answer }` |
| `POST` | `/api/sync/{id}/rollback` | Restore snapshot by `{ target_sync_version }` |
| `POST` | `/api/sync/{id}/style-suggestion` | `{ suggestion_id, action: "accept" \| "dismiss" }` (opt-in Style Memory updates) |

### Browser refinement and lemma suggestions

- Lean → Human output is refined by default through `/api/translate`. Refinement is not presented as a separate UI action. Mode or style changes reuse the cached `lowered` proof via `/api/refine`, without rerunning Lean extraction.
- Human → Lean requests lemma suggestions only while displaying clarification gaps, and only for `ambiguous_definition`, `multiple_mathlib_matches`, and `unjustified_step`. Query `/api/env/search` with the gap's `trigger_text`, `kind=theorem`, and a small result limit; selecting a candidate fills that gap's answer. If no environment index is configured, show that suggestions are unavailable but leave clarification usable.

### Phase 4 UI Behavior Checklist
- Always send `expected_sync_version` on `/api/sync/{id}/edit`; on HTTP `409`, refresh workspace before retrying.
- Show open `conflicts[]` with explicit **Keep Human / Keep Lean / Merge Manual** choices (backend never auto-overwrites conflicts).
- Render `style_suggestions[]` where `status === "pending"` as dismissible toast/chips with **Accept / Dismiss** (backend never silently modifies `profile.json`).
- Surface `alerts[]` prominently (`sorry_introduced`, `custom_axiom_introduced`, `header_weakened`, `stale_resolution`, `conflict_detected`, `verification_error`).

### Phase 4 Frontend Workflow

The **Sync workspace** sidebar view now creates and resumes a linked workspace through the Phase 4 API:

1. Paste Lean source and optionally provide its human explanation. Leaving the explanation blank lets the backend generate it. The example button fills both inputs without starting a request.
2. Create the workspace with `POST /api/sync/init`. The browser stores the active `workspace_id` locally and loads that workspace when the view is opened again.
3. Edit either pane and explicitly sync it. Each edit includes the displayed `sync_version`; on `409`, reload the server copy and ask the user to reapply their edit rather than overwriting newer work.
4. Use the workspace toolbar to refresh, run a roundtrip audit, or restore a selected snapshot. The audit report lists each issue; snapshots are selected by version.
5. Review open conflicts and choose **Keep Human**, **Keep Lean**, or a manual merge. Resolve open clarification gaps with a listed answer or free-text response. Pending style suggestions require an explicit accept or dismiss action.
6. Keep proof-integrity alerts and workspace status visible after every server response. They are returned in the workspace data and must not be inferred from a successful HTTP response alone.

The active workspace identifier is stored under `proofflow_sync_workspace_id` in browser local storage. Workspace contents remain server-side in `output/sync/`; clearing browser storage only removes the browser's active-workspace pointer.

The synced human-proof pane defaults to a rendered Markdown preview with MathJax support for `$...$`, `$$...$$`, `\(...\)`, and `\[...\]`; switch to **Edit** to change the original text. MathJax is loaded from jsDelivr, so when that CDN is unavailable the pane keeps the source readable and shows a math-rendering status. Workspace loading and mutating requests display an inline spinner and busy state.

---

## 7. Quick Test / Mock Data Tips for Frontend Dev

- You can develop the entire UI **without Lean or an LLM API key** by passing `--backend none --skip-verify` to `formalize_cli.py` and `--backend none` to `cli.py`.
- Run `python3 -m unittest discover -s tests -v` to verify all 20 backend tests pass locally.
- Environment keys (`OPENAI_BASE_URL`, `OPENAI_API_KEY`, `OPENAI_MODEL`, `GEMINI_API_KEY`) must stay **server-side only** — never expose them in browser bundles.
