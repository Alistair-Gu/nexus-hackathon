# Bidirectional Lean 4 ↔ Human Proof Translator — Phase 1 Technical Handoff

This guide documents the working **Phase 1 MVP** (`Lean 4 → Human Proof`) so backend contributors can refine the extraction and translation pipeline and frontend developers can build a UI on top of stable JSON contracts.

## 1. Quick Start

### Prerequisites

* **Lean 4 toolchain:** `leanprover/lean4:v4.37.1` (managed via `elan`)

* **Python:** 3.10+ (zero third-party pip packages required; standard library only)

* **Optional LLM configuration:** `GEMINI_API_KEY` (default model `gemini-3.5-flash-lite`) or an OpenAI-compatible endpoint configured with `OPENAI_BASE_URL`, `OPENAI_MODEL`, and, when required, `OPENAI_API_KEY` (default OpenAI model: `gpt-4o-mini`)

### Build the Lean Extractor

```bash
cd lean_extractor
lake build
cd ..
```

### Run End-to-End (Offline / Deterministic Fallback)

```bash
python3 lean_extractor/src/cli.py lean_extractor/examples/Demo.lean \
  --mode standard \
  --backend none
```

### Run End-to-End (With LLM Prose Refinement)

```bash
export GEMINI_API_KEY="your-key"
python3 lean_extractor/src/cli.py lean_extractor/examples/Demo.lean \
  --mode standard
```

For an OpenAI-compatible service, set its API base URL (including `/v1`) and model.
`OPENAI_API_KEY` is optional for local services that do not require authentication:

```bash
export OPENAI_BASE_URL="http://localhost:8000/v1"
export OPENAI_MODEL="your-model"
# export OPENAI_API_KEY="your-key"  # only if the service requires it
python3 lean_extractor/src/cli.py lean_extractor/examples/Demo.lean \
  --backend openai \
  --mode standard
```

Supported modes: `concise`, `standard`, `annotated`.

### Run on a Mathlib or Multi-File Lake Project *(New)*

`cli.py` automatically detects `import` lines and walks upward to find the nearest `lakefile.lean` / `lakefile.toml`, running `lake env <extract> <file.lean>` inside that project's directory so external `.olean` files resolve via `LEAN_PATH`. Self-contained files without `import` lines skip `lake env` automatically.

```bash
# Auto-detects the target project's lakefile.lean / lakefile.toml
python3 lean_extractor/src/cli.py /path/to/my_mathlib_project/MyProof.lean \
  --mode standard

# Or pass the project root explicitly
python3 lean_extractor/src/cli.py /path/to/my_mathlib_project/MyProof.lean \
  --project-dir /path/to/my_mathlib_project \
  --mode standard
```

### Generated Output Structure

Running `cli.py` writes each stage to its own independent folder under `output/` (configurable with `--out-root`):

```text
output/
├── ir/<stem>.ir.json                 # Nested, span-indexed Proof IR
├── lowered/<stem>.lowered.json       # Deterministic English lowering (structured)
├── lowered/<stem>.lowered.md         # Deterministic English lowering (preview)
├── style/profile.json                # Editable User Proof-Style Memory
├── refined/<stem>.<mode>.json        # Final prose blocks + ir_refs + validation
├── refined/<stem>.<mode>.md          # Final human-readable Markdown proof
└── validation/<stem>.validation.json # Fidelity validator report
```

## 2. Project Layout & Module Responsibilities

```text
lean_extractor/
├── lean-toolchain          # Pinned Lean 4 version
├── lakefile.lean           # Lake manifest (supportInterpreter := true)
├── Extract.lean            # Lean 4 InfoTree + axiom/sorry/span extractor
├── examples/
│   └── Demo.lean           # Sample self-contained file (induction + sorry)
└── src/
    ├── ir_builder.py       # Raw extractor JSON -> nested Proof IR JSON
    ├── lowerer.py          # Deterministic Proof IR -> literal English outline
    ├── style_memory.py     # Editable User Proof-Style Memory profile & CLI
    ├── validator.py        # Deterministic fidelity checker (gatekeeper)
    ├── refiner.py          # LLM prose refinement + retry + fallback
    └── cli.py              # Single-command runner (+ Lake/Mathlib import support)
```

### Pipeline Flow

```text
.lean file
   │
   ▼
[1] Extract.lean (compiled binary: .lake/build/bin/extract)
    • Run via `lake env` automatically when imports + a Lake root are detected
    • Elaborates file with InfoTree recording enabled
    • Extracts theorem declarations, types, spans, axioms/sorryAx, diagnostics
    • Emits flat TacticInfo step list with before/after goals and spans
   │
   ▼
[2] src/ir_builder.py
    • Deduplicates overlapping InfoTree nodes on identical spans
    • Filters no-op tactic steps (unchanged goals, no sorry/admit)
    • Nests tactic steps strictly by source-span containment
    • Assigns each step to its owning theorem span (or unassigned_steps)
    • Assigns stable hierarchical IDs: thm_1, thm_1.s1, thm_1.s1.1, ...
   │
   ▼
[3] src/lowerer.py
    • Rule-based tactic-head lowering (zero LLM calls, zero hallucinations)
    • Never drops unknown tactics (emits verbatim tactic + goal delta)
    • Flags `sorry`/`admit` as explicit [OPEN OBLIGATION] warnings
   │
   ▼
[4] src/style_memory.py
    • Loads/validates editable JSON profile (output/style/profile.json)
    • Controls layout, exposition order, signposting, base-case style, phrasing
   │
   ▼
[5] src/refiner.py  ◄──►  [6] src/validator.py
    • Calls Gemini or OpenAI-compatible API (or deterministic fallback)
    • Validates traceability, sorry/axiom disclosure, binders, quantifiers
    • Retries once with targeted violation feedback on failure
    • Falls back deterministically to the lowered outline if still invalid
```

## 3. Data Contracts for Frontend Integration

A frontend can either shell out to `cli.py` (or a thin HTTP/WebSocket wrapper around it) and consume the JSON files directly.

### 3.1 Proof IR (`output/ir/<stem>.ir.json`)

```json
{
  "file": "lean_extractor/examples/Demo.lean",
  "theorems": [
    {
      "id": "thm_1",
      "name": "add_zero_demo",
      "type": "∀ (n : Nat), n + 0 = n",
      "span": { "start_line": 1, "start_col": 0, "end_line": 4, "end_col": 26 },
      "axioms_used": ["propext"],
      "has_sorry": false,
      "has_custom_axioms": false,
      "steps": [
        {
          "id": "thm_1.s1",
          "kind": "tactic",
          "tactic": "induction n with ...",
          "span": { "start_line": 2, "start_col": 2, "end_line": 4, "end_col": 26 },
          "goals_before": ["n : Nat\n⊢ n + 0 = n"],
          "goals_after": [],
          "has_sorry": false,
          "children": []
        }
      ]
    }
  ],
  "unassigned_steps": [],
  "diagnostics": [],
  "has_errors": false,
  "has_sorry": false
}
```

**How the frontend should use this:**

* Build a lookup map `step_id -> { span, tactic, goals_before, goals_after, has_sorry }`.

* Use `span` (1-indexed `start_line`, `start_col`, `end_line`, `end_col`) to highlight exact lines/columns in the Lean editor pane when a user hovers or clicks a sentence in the Human Proof pane.

* Show a persistent warning badge on any theorem where `has_sorry === true` or `has_custom_axioms === true`.

* Surface `diagnostics[]` (`severity`, `line`, `col`, `message`) as inline editor markers.

### 3.2 Style Profile (`output/style/profile.json`)

```json
{
  "exposition_order": "match_lean",
  "layout": "flowing_paragraphs",
  "lemma_signposting": "explicit",
  "base_case_style": "explicit_label",
  "phrasing": {
    "introduce_variable": "Let",
    "introduce_assumption": "Assume",
    "introduce_goal": "It suffices to show",
    "induction": "We proceed by induction on",
    "cases": "We consider cases on",
    "contradiction": "This gives a contradiction",
    "reflexivity": "This holds by reflexivity",
    "simplification": "Simplifying yields",
    "intermediate_claim": "We claim that"
  },
  "custom_notes": []
}
```

**Allowed enum values (validated by `style_memory.py`):**

* `exposition_order`: `"match_lean"` | `"forward"` | `"backward"`

* `layout`: `"flowing_paragraphs"` | `"numbered_steps"` | `"structured_bullets"`

* `lemma_signposting`: `"explicit"` | `"minimal"`

* `base_case_style`: `"explicit_label"` | `"inline"`

A Settings drawer in the UI can read/write this JSON (or call `style_memory.py --set KEY=VALUE`) and re-run refinement without re-running Lean extraction.

### 3.3 Refined Output (`output/refined/<stem>.<mode>.json`)

```json
{
  "mode": "standard",
  "used_fallback": false,
  "refined": {
    "file": "lean_extractor/examples/Demo.lean",
    "mode": "standard",
    "theorems": [
      {
        "id": "thm_1",
        "header": "Theorem `add_zero_demo`: ...",
        "warnings": [],
        "blocks": [
          {
            "text": "We proceed by induction on n. [thm_1.s1]",
            "ir_refs": ["thm_1.s1"]
          }
        ]
      }
    ]
  },
  "validation": {
    "file": "lean_extractor/examples/Demo.lean",
    "passed": true,
    "error_count": 0,
    "warning_count": 0,
    "referenced_ids": ["thm_1.s1"],
    "known_step_ids": ["thm_1.s1"],
    "violations": []
  }
}
```

**Frontend rendering contract:**

* Render each `block.text` in the **Human Proof** pane as a clickable/hoverable span linked to `block.ir_refs`.

* Always show a clear banner when `used_fallback === true` (explaining that deterministic fallback prose is shown instead of LLM-smoothed prose).

* Display `thm.warnings[]` prominently above the proof body—never collapse or hide `sorry` or custom-axiom notices.

* Show validation status from `validation.passed`, `error_count`, `warning_count`, and `violations[]` (`code`, `severity`, `theorem_id`, `message`, `ir_refs`).

### 3.4 Recommended UI Layout (Aligned with Program Outline)

* **Left sidebar:** Browsing history / translated files + Style Profile quick-editor drawer.

* **Main two-pane workspace:**

  * **Pane A — Human Proof:** Mode selector (`concise` / `standard` / `annotated`), rendered blocks with hover-linking via `ir_refs`, warning badges for `sorry`/custom axioms, and validation badge (`PASS` / `FAIL` / `FALLBACK`).

  * **Pane B — Lean 4 Source & Goal Inspector:** Read-only (Phase 1) code viewer highlighting the active `span`, plus a compact tactic-state panel showing `goals_before` → `goals_after` for the selected step.

* **Future Phases (2–4):** Reuse the same two-pane shell by adding a `Clarifications / Missing Info` panel that collapses once all `gap` items are resolved and fills with verified Lean 4 code.

## 4. Lean 4 (`v4.37.1`) Implementation Notes & Known Gotchas

Keep these in mind when modifying `Extract.lean` or upgrading Lean:

1. **`lakefile.lean` handling:** Keep `supportInterpreter := true` on the `extract` executable so the compiled binary can run Lean's elaborator on target `.lean` files. Always run `lake build` from inside `lean_extractor/` (and open `lean_extractor/` as the VS Code workspace root)—never run `lean lakefile.lean` or `extract lakefile.lean`, which triggers `Lake.DSL` command-elaborator errors.

2. **`enableInitializersExecution` is required:** `main` is marked `unsafe` and calls `enableInitializersExecution` right after `initSearchPath (← findSysroot)` so `Init` notations and tactics (`+`, `sorry`, `induction`, `simp`, `rfl`) load properly. Do **not** pass `loadExts := true` to `processHeader` (that option belongs to `importModules`).

3. **Toolchain matching for external `.olean` files *(New)*:** Lean `.olean` files are strictly version-matched. When translating a Mathlib or multi-file Lake project, `lean_extractor/lean-toolchain` must match the target project's Lean version (or maintain a compiled `extract` binary per toolchain).

4. **`String.trim` was removed:** Use `.trimAscii.toString` instead.

5. **Axiom collection:** `getAxiomsFor` uses a pure DFS over `env.find?` (`cinfo.type.getUsedConstants` and `cinfo.value?`) to stay resilient across Lean 4.x releases where `CollectAxioms.collect` imports/namespaces may shift.

6. **`CoreM.toIO'` returns `Except`:** Always match on `.ok (val, _)` / `.error err`.

7. **JSON list typing in Lean:** Explicitly type `fields : List (String × Json)` and wrap values with `Json.str` / `Json.bool` when appending `++ spanField`.

## 5. Recommended Refinements for Phase 1 Contributors

### High-Impact Backend Upgrades

1. **Structured theorem binders (`hypotheses`):** Replace `Meta.ppExpr ti.type` in `Extract.lean` with `Meta.forallTelescope ti.type fun xs body => ...` so each parameter/hypothesis is emitted as `{ name, type, binderInfo }` instead of relying on regex parsing in `validator.py`.

2. **Term-mode proof extraction:** Add support for term-mode theorems (`theorem foo : P := fun h => h`) that produce no `TacticInfo` nodes by extracting top-level `TermInfo` nodes or the elaborated proof term.

3. **~~Project / Mathlib import support~~ *(Implemented)*:** `cli.py` now supports `--project-dir` plus automatic `import` + Lake root detection (`_detect_lake_root`), invoking `lake env <extract> <file.lean>` inside the target project directory when needed.

4. **Persistent warm process / HTTP API:** Wrap `cli.py` (and eventually a Lean REPL worker) in a lightweight FastAPI server so the frontend can request:

   * `POST /api/translate` (run full pipeline, accepting optional `project_dir`)

   * `POST /api/refine` (re-run only `refiner.py` when mode or style changes, skipping Lean elaboration)

   * `GET/PUT /api/style` (read/update `output/style/profile.json`)

5. **Tighter lowering rules:** Expand `src/lowerer.py` for common compound tactics (`calc` blocks, `match` arms, `rw [...] at h`, `simp only [...]`).

6. **Benchmark suite:** Add 10–15 self-contained `.lean` fixtures in `lean_extractor/examples/` covering direct term proofs, nested induction, `have`/`calc`, `sorry`, and custom axioms; track extraction success rate, validator pass rate, and latency.

### Guardrails Never to Break

* **Never hide `sorry`, `admit`, or custom axioms:** Every UI view, mode (`concise` included), and API response must surface them prominently.

* **Fidelity beats style:** `style_memory.py` may reshape tone, paragraphing, and connective phrasing, but `validator.py` must gate every LLM output and fall back deterministically if validation fails.

* **No regex-only Lean parsing:** Keep elaboration, types, goals, and spans sourced from Lean 4's `InfoTree` and `Environment`.