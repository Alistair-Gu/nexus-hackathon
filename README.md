# Bidirectional Lean 4 ↔ Human Proof Translator

An end-to-end **Lean 4 ↔ Human Proof** translation pipeline built around a strict **no-silent-assumptions** constraint: missing types, implicit hypotheses, ambiguous definitions, and unjustified steps pause for user clarification instead of being guessed.

- **Phase 1 (Lean 4 → Human):** Exact `InfoTree` extraction, structured theorem binders, deterministic Proof IR & lowering, editable User Proof-Style Memory, optional LLM prose refinement, and strict fidelity validation.
- **Phase 2 (Human → Lean Skeleton):** Parses Markdown/LaTeX or plain-English proofs into `DraftIR`, runs deterministic gap detection, collects user clarifications via `formalize_cli.py`, and emits header-locked Lean 4 skeletons (`sorry` bodies).
- **Phase 3 (Full Proof Synthesis & Repair Loop):** Cached SQLite FTS5 Mathlib/local declaration index (`EnvIndex.lean` + `env_resolver.py`), persistent warm Lean 4 LSP backend (`lake env lean --server`), body-only tactic synthesis, mechanical-vs-semantic error triage, and bounded repair enforcing header-lock & no-unapproved-`sorry`/axiom invariants.

---

## Features

- **Exact InfoTree & Binder Extraction (`Extract.lean`):** Emits theorem declarations, elaborated types, structured `hypotheses[]` (`name`, `type`, `binder_info`), `conclusion`, source spans, axioms/`sorryAx`, diagnostics, and `TacticInfo` steps.
- **"Ask, Don't Assume" Clarification Engine:** Deterministically blocks synthesis for `missing_type`, `implicit_hypothesis`, `ambiguous_definition`, `multiple_mathlib_matches`, `unjustified_step`, and escalated verification errors.
- **Header-Lock & Fidelity Guardrails:**
  - Phase 1 `validator.py` rejects unknown IR refs, hidden `sorry`/custom axioms, dropped binders, omitted theorems (`missing_theorem`), and hallucinated tactic claims (`hallucinated_tactic`), falling back deterministically to the lowered outline.
  - Phase 3 `repair_loop.py` rejects any edit that mutates locked theorem headers or introduces unapproved `sorry`/`admit`/`axiom`.
- **Warm Lean 4 LSP & Mathlib Support:** Auto-detects Lake project roots (`lakefile.lean` / `lakefile.toml`) for `lake env`, supports persistent `lake env lean --server` LSP verification (with cold `lake env lean --json` fallback), and indexes declarations into cached SQLite FTS5.
- **User Proof-Style Memory:** Editable JSON profile (`output/style/profile.json`) controlling layout, exposition order, signposting, base-case handling, and phrasing.
- **Zero Third-Party Python Dependencies:** Uses Python standard library only (`urllib.request`, `sqlite3` FTS5, `json`, `unittest`).

---

## Quick Start

### Prerequisites

- **Lean 4 toolchain:** `leanprover/lean4:v4.37.1` (managed via `elan`; pinned in `lean_extractor/lean-toolchain`, with `lean-toolchain.txt` symlinked for compatibility)
- **Python:** `3.9+` (stdlib only, SQLite FTS5 enabled)
- **Optional LLM config:**
  - **Gemini:** `GEMINI_API_KEY` (optional `GEMINI_MODEL`, default `gemini-2.5-flash`)
  - **OpenAI-compatible endpoint:** `OPENAI_BASE_URL`, `OPENAI_MODEL` (default `gpt-4o-mini`), and `OPENAI_API_KEY`

### 1. Build Lean Executables (`extract` & `env_index`)

```bash
cd lean_extractor
lake build
cd ..
```

### 2. Phase 1 — Lean 4 → Human Proof

**Offline / Deterministic Fallback:**
```bash
python3 lean_extractor/src/cli.py lean_extractor/examples/Demo.lean \
  --mode standard \
  --backend none
```

**With OpenAI-Compatible API (or Gemini if `GEMINI_API_KEY` is set):**
```bash
export OPENAI_BASE_URL="https://api.openai-next.com/v1"
export OPENAI_API_KEY="your-key"
export OPENAI_MODEL="gpt-4o-mini"
python3 lean_extractor/src/cli.py lean_extractor/examples/01_logic.lean \
  --backend openai \
  --mode standard
```

**Supported modes:** `concise`, `standard`, `annotated`.  
For Mathlib / multi-file Lake projects, `cli.py` auto-detects imports and runs inside the project root via `lake env` (or pass `--project-dir /path/to/project`).

### 3. Phase 2 & 3 — Human Proof / LaTeX → Lean 4

**Interactive skeleton synthesis (Phase 2 default):**
```bash
python3 lean_extractor/src/formalize_cli.py \
  --text "For all x, y, x + y = y + x." \
  --lean-backend lsp
```

**Non-interactive pause & resume (useful for UI / CI):**
```bash
# Step 1: Parses input, detects gaps, saves session JSON, exits with code 3
python3 lean_extractor/src/formalize_cli.py my_proof.tex \
  --no-interactive \
  --backend openai

# Step 2: Resume with user answers JSON, emit verified skeleton
python3 lean_extractor/src/formalize_cli.py \
  --resume <session_id> \
  --answers answers.json \
  --lean-backend lsp
```

**Full proof body synthesis & repair loop (Phase 3):**
```bash
python3 lean_extractor/src/formalize_cli.py my_proof.tex \
  --full \
  --lean-backend lsp \
  --env-index output/env_index/project.sqlite \
  --project-dir /path/to/lake_project
```

**Exit codes for `formalize_cli.py`:**
- `0` — Complete (`HEADER_VERIFIED` in skeleton mode or `COMPLETE` in `--full` mode)
- `3` — Paused (`AWAITING_USER_CLARIFICATION`; session saved under `output/sessions/<session_id>.json`)
- `1` — Error (missing file, parse/verification error, or invalid arguments)

### 4. Run Unit & Benchmark Tests (No Lean or API Key Required)

```bash
python3 -m unittest discover -s tests -v
```

---

## Project Layout

```text
.
├── README.md
├── FRONTEND_HANDOFF.md           # Full JSON contracts & UI integration guide
├── requirements.txt              # Python/Lean prerequisites & env vars (zero pip deps)
├── benchmarks/
│   ├── phase2_gap_suite/         # Incomplete & complete statement benchmarks
│   └── phase3_synthesis_suite/   # Adversarial anti-cheat & triage cases
├── tests/
│   └── test_phase2_3.py          # Phase 1 regression + Phase 2/3 test suite (11 tests)
└── lean_extractor/
    ├── lean-toolchain            # Pinned Lean 4 version (v4.37.1)
    ├── lean-toolchain.txt        # Symlink -> lean-toolchain
    ├── lakefile.lean             # Builds `extract` and `env_index`
    ├── Extract.lean              # InfoTree, structured binders, axioms/sorry, spans
    ├── EnvIndex.lean             # Declaration JSONL dumper for Mathlib/local indexing
    ├── lean_extractor_guide.md   # Phase 1 technical & Lean v4.37.1 gotchas
    ├── examples/                 # Demo.lean + 01..05 Lean example files
    └── src/
        ├── llm_client.py         # Shared Gemini / OpenAI-compatible HTTP client
        ├── lean_runner.py        # Shared `extract` runner & cold Lean JSON backend
        ├── lean_repl.py          # Persistent `lake env lean --server` LSP backend
        ├── ir_builder.py         # Raw extractor JSON -> nested Proof IR
        ├── lowerer.py            # Deterministic Proof IR -> English outline
        ├── style_memory.py       # Editable User Proof-Style Memory profile & CLI
        ├── validator.py          # Fidelity, missing-theorem & hallucination gatekeeper
        ├── refiner.py            # LLM prose refiner + retry + fallback
        ├── cli.py                # Phase 1 CLI (Lean -> Human)
        ├── draft_ir.py           # Phase 2/3 schemas & ClarificationSession state
        ├── human_parser.py       # LaTeX/Markdown/English -> DraftIR extractor
        ├── gap_detector.py       # Deterministic gap checker & unbound-var guard
        ├── clarification_engine.py # Patch application, history & re-check loop
        ├── skeleton_synthesizer.py # Deterministic header + sorry skeleton builder
        ├── env_resolver.py       # Cached SQLite FTS5 index & ambiguity detector
        ├── error_triage.py       # Mechanical vs. semantic diagnostic classifier
        ├── proof_synthesizer.py  # Body-only tactic synthesis (respects header lock)
        ├── repair_loop.py        # Bounded repair + header-lock & placeholder audits
        └── formalize_cli.py      # Phase 2/3 CLI (Human -> Lean)
```

---

## Generated Output Structure

```text
output/
├── ir/<stem>.ir.json                  # Phase 1: nested, span-indexed Proof IR
├── lowered/<stem>.lowered.{json,md}   # Phase 1: deterministic English lowering
├── style/profile.json                 # Editable User Proof-Style Memory
├── refined/<stem>.<mode>.{json,md}    # Phase 1: final prose + ir_refs + validation
├── validation/<stem>.validation.json  # Phase 1: fidelity validator report
├── formalize/                         # Phase 2/3: .draft.json, .skeleton.lean, .proof.lean
├── sessions/<session_id>.json         # Phase 2/3: resumable ClarificationSession state
└── env_index/<cache>.sqlite           # Phase 3: cached SQLite FTS5 declaration index
```

---

## Further Reading

- **[FRONTEND_HANDOFF.md](FRONTEND_HANDOFF.md)** — UI layout, session state machine, exit codes, and complete JSON contracts for frontend integration.
- **[lean_extractor/lean_extractor_guide.md](lean_extractor/lean_extractor_guide.md)** — Lean 4 `v4.37.1` implementation notes and Phase 1 gotchas.
- **[lean_proof_translator_outline.md](lean_proof_translator_outline.md)** — High-level program design outline.
