# Bidirectional Lean 4 ↔ Human Proof Translator 

# Phase 1

A **Lean 4 → Human Proof** translation pipeline that extracts structured tactic states, spans, axioms, and open obligations from Lean 4 files, lowers them deterministically to an English outline, and optionally refines them into readable prose gated by a strict fidelity validator.

---

## Features

- **Exact InfoTree Extraction:** Extracts theorem declarations, types, source spans, axioms/`sorryAx`, diagnostics, and `TacticInfo` steps directly from Lean 4 (`v4.37.1`).
- **Deterministic Proof IR & Lowering:** Builds a nested, span-indexed Proof IR and lowers tactics to literal English with zero LLM calls and zero hallucinations.
- **LLM Prose Refinement (Optional):** Smooths outlines using **Gemini** (`gemini-2.5-flash`) or any **OpenAI-compatible** API, with automatic retry and deterministic fallback.
- **Strict Fidelity Validation:** Gates every LLM output on traceability (`ir_refs`), `sorry`/axiom disclosure, binders, and quantifiers.
- **User Proof-Style Memory:** Editable JSON profile (`output/style/profile.json`) controlling layout, exposition order, signposting, and phrasing.
- **Mathlib & Multi-File Lake Support:** Automatically detects `import` lines and invokes `lake env` inside the target project's root directory.

---

## Quick Start

### Prerequisites

- **Lean 4 toolchain:** `leanprover/lean4:v4.37.1` (managed via `elan`)
- **Python:** 3.10+ (standard library only; no third-party pip packages required)
- **Optional LLM config:**
  - `GEMINI_API_KEY` (default model: `gemini-2.5-flash`)
  - Or an OpenAI-compatible endpoint: `OPENAI_BASE_URL`, `OPENAI_MODEL`, and (if required) `OPENAI_API_KEY` (default model: `gpt-4o-mini`)

### 1. Build the Lean Extractor

```bash
cd lean_extractor
lake build
cd ..
```

### 2. Run End-to-End

**Offline / Deterministic Fallback:**
```bash
python3 lean_extractor/src/cli.py lean_extractor/examples/Demo.lean \
  --mode standard \
  --backend none
```

**With Gemini Prose Refinement:**
```bash
export GEMINI_API_KEY="your-key"
python3 lean_extractor/src/cli.py lean_extractor/examples/Demo.lean \
  --mode standard
```

**With an OpenAI-Compatible Endpoint:**
```bash
export OPENAI_BASE_URL="http://localhost:8000/v1"
export OPENAI_MODEL="your-model"
# export OPENAI_API_KEY="your-key"  # only if required
python3 lean_extractor/src/cli.py lean_extractor/examples/Demo.lean \
  --backend openai \
  --mode standard
```

**Supported modes:** `concise`, `standard`, `annotated`

### 3. Run on a Mathlib or Multi-File Lake Project

`cli.py` automatically detects `import` lines and walks upward to find the nearest `lakefile.lean` / `lakefile.toml`:

```bash
# Auto-detect project root
python3 lean_extractor/src/cli.py /path/to/my_mathlib_project/MyProof.lean \
  --mode standard

# Specify project root explicitly
python3 lean_extractor/src/cli.py /path/to/my_mathlib_project/MyProof.lean \
  --project-dir /path/to/my_mathlib_project \
  --mode standard
```

> **Note:** Lean `.olean` files are strictly version-matched. Ensure `lean_extractor/lean-toolchain` matches the target project's Lean version.

---

## Project Layout

```text
lean_extractor/
├── lean-toolchain          # Pinned Lean 4 version (v4.37.1)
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
    └── cli.py              # Single-command runner (+ Lake/Mathlib support)
```

---

## Generated Output Structure

Running `cli.py` writes each stage to its own folder under `output/` (configurable with `--out-root`):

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

---

## Architecture & Pipeline

1. **`Extract.lean`** — Elaborates the `.lean` file with InfoTree recording enabled, outputting theorem declarations, types, spans, axioms/`sorryAx`, diagnostics, and flat `TacticInfo` steps.
2. **`ir_builder.py`** — Deduplicates overlapping InfoTree nodes, filters no-op steps, nests steps by source-span containment, and assigns stable IDs (`thm_1`, `thm_1.s1`, `thm_1.s1.1`, ...).
3. **`lowerer.py`** — Rule-based tactic-head lowering to English. Unknown tactics are never dropped, and `sorry`/`admit` are flagged as `[OPEN OBLIGATION]`.
4. **`style_memory.py`** — Loads and validates `output/style/profile.json` (`exposition_order`, `layout`, `lemma_signposting`, `base_case_style`, `phrasing`).
5. **`refiner.py` ↔ `validator.py`** — Calls the configured LLM (or falls back deterministically), validates fidelity, retries once on failure with targeted feedback, and falls back to the lowered outline if still invalid.

---

## Key JSON Contracts (Frontend Integration)

- **Proof IR (`output/ir/<stem>.ir.json`):** Maps `step_id -> { span, tactic, goals_before, goals_after, has_sorry }` using 1-indexed spans for editor highlighting and inline `diagnostics[]`.
- **Style Profile (`output/style/profile.json`):**
  - `exposition_order`: `"match_lean"` | `"forward"` | `"backward"`
  - `layout`: `"flowing_paragraphs"` | `"numbered_steps"` | `"structured_bullets"`
  - `lemma_signposting`: `"explicit"` | `"minimal"`
  - `base_case_style`: `"explicit_label"` | `"inline"`
- **Refined Output (`output/refined/<stem>.<mode>.json`):** Provides `refined.theorems[].blocks[]` (with `text` and `ir_refs`), `used_fallback`, `warnings[]`, and the full `validation` report.

---

## Core Guardrails

- **Never hide `sorry`, `admit`, or custom axioms:** Every mode (including `concise`) and UI view must surface them prominently.
- **Fidelity beats style:** `validator.py` gates all LLM output and falls back deterministically on failure.
- **No regex-only Lean parsing:** All types, goals, and spans come from Lean 4's `InfoTree` and `Environment`.

---

## Further Reading

See `lean_extractor_guide.md` for full JSON schema examples, Lean 4 `v4.37.1` implementation gotchas, UI layout recommendations, and the Phase 1 contributor roadmap.
