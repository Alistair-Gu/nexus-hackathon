# Frontend Developer Handoff — Bidirectional Lean 4 ↔ Human Proof Translator

This guide gives you everything needed to build the web app (or VS Code extension UI) on top of the Phase 1–3 backend without needing to inspect Lean internals.

Currently the backend exposes **stable CLI commands and JSON files** under `output/`. You can wrap them directly in a thin HTTP/WebSocket API (e.g., FastAPI/Express) or invoke them as subprocesses from your server.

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
    - **Transition after confirmation:** Once all blocking gaps are resolved and Lean verifies the output (`HEADER_VERIFIED` or `COMPLETE`), **collapse the clarification panel into an expander** and display the **Verified Lean 4** code in its original position.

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
| `header_change_request` | Repair loop refused to silently alter a locked header or add `sorry`/`axiom` | Prominent warning dialog requiring explicit approval |

### 4.3 `answers.json` Format (Frontend → Backend)

Map `gap_id` → either an option `id` string, free-text string, or structured resolution object:

```json
{
  "gap_1": "nat",
  "gap_2": "add_le",
  "gap_3": { "kind": "allow_sorry", "target_step_id": "draft_thm_1.s1" },
  "gap_4": { "kind": "supply_lemma", "lemma_text": "Nat.add_comm" },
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

---

## 6. Recommended Thin API Wrapper Endpoints

If wrapping the CLI in FastAPI/Node, these 7 routes cover the entire UI:

| Method | Endpoint | Backend Mapping |
| :--- | :--- | :--- |
| `POST` | `/api/translate` | `cli.py` (Phase 1 Lean → Human) |
| `POST` | `/api/refine` | `refiner.py` (re-render mode/style without re-running Lean) |
| `GET/PUT` | `/api/style` | Read/write `output/style/profile.json` via `style_memory.py` |
| `POST` | `/api/formalize/start` | `formalize_cli.py --no-interactive` → returns `ClarificationSession` |
| `POST` | `/api/formalize/{id}/answer` | `formalize_cli.py --resume <id> --answers <tmp.json>` → returns updated session |
| `POST` | `/api/formalize/{id}/synthesize` | `formalize_cli.py --resume <id> --full` → returns verified proof & `repair_attempts` |
| `GET` | `/api/env/search?q=...` | `EnvResolver.search(q)` (optional Mathlib autocomplete) |

---

## 7. Quick Test / Mock Data Tips for Frontend Dev

- You can develop the entire UI **without Lean or an LLM API key** by passing `--backend none --skip-verify` to `formalize_cli.py` and `--backend none` to `cli.py`.
- Run `python3 -m unittest discover -s tests -v` to verify all 11 backend tests pass locally.
- Environment keys (`OPENAI_BASE_URL`, `OPENAI_API_KEY`, `OPENAI_MODEL`, `GEMINI_API_KEY`) must stay **server-side only** — never expose them in browser bundles.
