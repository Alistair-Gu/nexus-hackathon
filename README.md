# Bidirectional Lean 4 ↔ Human Proof Translator

## User Instructions

1. Build the Lean extractor once with `(cd lean_extractor && lake build)`. The parentheses keep your terminal in the repository root.
2. Start the backend from the repository root on port `8765`(This start the backend without LLM. See "Start with an LLM" for LLM configuration. )
   ```bash
   python3 lean_extractor/src/server.py --host 127.0.0.1 --port 8765 --backend none
   ```
3. From the repository root (the directory containing this `README.md`), start the frontend in a second terminal:
   ```bash
   python3 -m http.server 4173 --directory frontend
   ```
4. Open <http://127.0.0.1:4173> and choose **Extract proof** for Lean → Human or **Generate Lean** for Human → Lean. Upload `.lean` source in Lean → Human, or `.md`, `.markdown`, `.tex`, and `.latex` documents in Human → Lean. Recent sessions use the first Lean theorem name (or the uploaded filename) by default; select **•••** beside a session to rename it.
5. Use `--backend openai` or `--backend gemini` only after setting the matching provider credentials in the backend terminal. Never place API keys in frontend files.

note: If you encounter any problem, please refer to "6. Troubleshooting the local servers"

### Start with an LLM

For OpenAI or an OpenAI-compatible provider, configure the key, base URL, and model in the same terminal that starts the backend:

```bash
export OPENAI_API_KEY="your-new-key"
export OPENAI_BASE_URL="https://api.openai.com/v1"
export OPENAI_MODEL="your-mode;"

python3 lean_extractor/src/server.py \
  --host 127.0.0.1 \
  --port 8765 \
  --backend openai
```

The backend sends requests to `${OPENAI_BASE_URL}/chat/completions`, so the key and URL must belong to the same provider. For another OpenAI-compatible service, replace both `OPENAI_BASE_URL` and `OPENAI_MODEL` with that service’s values.

For Gemini:

```bash
export GEMINI_API_KEY="your-new-key"
export GEMINI_MODEL="your-model"

python3 lean_extractor/src/server.py \
  --host 127.0.0.1 \
  --port 8765 \
  --backend gemini
```

Check that the backend is listening before opening the frontend:

```bash
curl http://127.0.0.1:8765/api/health
```

If the result is `401 Unauthorized`, the provider rejected the credential. Revoke exposed keys, create a replacement, verify it with the provider, and restart the backend from the same terminal where the environment variables were set.

---

## Introduction
An end-to-end **Lean 4 ↔ Human Proof** translation pipeline built around a strict **no-silent-assumptions** constraint: missing types, implicit hypotheses, ambiguous definitions, and unjustified steps pause for user clarification instead of being guessed.

- **Phase 1 (Lean 4 → Human):** Exact `InfoTree` extraction, structured theorem binders, deterministic Proof IR & lowering, editable User Proof-Style Memory, optional LLM prose refinement, and strict fidelity validation.
- **Phase 2 (Human → Lean Skeleton):** Parses Markdown/LaTeX or plain-English proofs into `DraftIR`, runs deterministic gap detection, collects user clarifications via `formalize_cli.py`, and emits header-locked Lean 4 skeletons (`sorry` bodies).
- **Phase 3 (Full Proof Synthesis & Repair Loop):** Cached SQLite FTS5 Mathlib/local declaration index (`EnvIndex.lean` + `env_resolver.py`), persistent warm Lean 4 LSP backend (`lake env lean --server`), body-only tactic synthesis, mechanical-vs-semantic error triage, and bounded repair enforcing header-lock & no-unapproved-`sorry`/axiom invariants.
- **Phase 4 (Bidirectional Sync & Polish):** Incremental three-way diffing (`sync_diff.py`), span-preserving splicing, pause-for-user conflict resolution, targeted stale-gap invalidation, opt-in Style Memory suggestions (`style_suggestions[]`), rollback snapshots, `sync_cli.py`, and a zero-dependency stdlib HTTP API server (`server.py`).

---

## Features

- **Exact InfoTree & Binder Extraction (`Extract.lean`):** Emits theorem declarations, elaborated types, structured `hypotheses[]` (`name`, `type`, `binder_info`), `conclusion`, source spans, axioms/`sorryAx`, diagnostics, and `TacticInfo` steps.
- **"Ask, Don't Assume" Clarification Engine:** Deterministically blocks synthesis for `missing_type`, `implicit_hypothesis`, `ambiguous_definition`, `multiple_mathlib_matches`, `unjustified_step`, and escalated verification errors.
- **Header-Lock & Fidelity Guardrails:**
  - Phase 1 `validator.py` rejects unknown IR refs, hidden `sorry`/custom axioms, dropped binders, omitted theorems (`missing_theorem`), and hallucinated tactic claims (`hallucinated_tactic`), falling back deterministically to the lowered outline.
  - Phase 3 `repair_loop.py` rejects any edit that mutates locked theorem headers or introduces unapproved `sorry`/`admit`/`axiom`.
- **Warm Lean 4 LSP & Mathlib Support:** Auto-detects Lake project roots (`lakefile.lean` / `lakefile.toml`) for `lake env`, supports persistent `lake env lean --server` LSP verification (with cold `lake env lean --json` fallback), and indexes declarations into cached SQLite FTS5.
- **Code Synthesizer:** Turns a clarified human proof into a complete Lean 4 proof file. It synthesizes tactic bodies under locked theorem headers, verifies them with Lean, and retries mechanical errors while preserving the no-unapproved-`sorry`/axiom rules. The Phase 3 output is written to `output/formalize/<session_id>.proof.lean`.
- **User Proof-Style Memory:** Editable JSON profile (`output/style/profile.json`) controlling layout, exposition order, signposting, base-case handling, and phrasing.
- **Zero Third-Party Python Dependencies:** Uses Python standard library only (`urllib.request`, `sqlite3` FTS5, `json`, `unittest`).

---

## Quick Start

### Prerequisites

- **Lean 4 toolchain:** `leanprover/lean4:v4.37.1` (managed via `elan`; pinned in `lean_extractor/lean-toolchain`, with `lean-toolchain.txt` symlinked for compatibility)
- **Python:** `3.10+` (stdlib only, SQLite FTS5 enabled)
- **Browser:** Any current browser with JavaScript enabled
- **Optional:** `curl` for health checks and API troubleshooting
- **Optional LLM config:**
  - **Gemini:** `GEMINI_API_KEY` (optional `GEMINI_MODEL`, default `gemini-3.5-flash-lite`)
  - **OpenAI-compatible endpoint:** `OPENAI_BASE_URL`, `OPENAI_MODEL` (default `gpt-4o-mini`), and `OPENAI_API_KEY`

### 1. Install or verify Lean and build the extractor

The backend cannot translate Lean source until the extractor executable has been built. Verify that Lake is available:

```bash
lake --version
```

If `lake` is not found, install the pinned toolchain with [elan](https://elan.lean-lang.org/), then run:

```bash
cd lean_extractor
lake build
cd ..
```

The extractor should exist at `lean_extractor/.lake/build/bin/extract` after a successful build.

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

This is the **Code Synthesizer** workflow. Resolve any blocking clarification gaps first; then it locks the theorem header, generates the Lean tactic body, verifies the result, and saves the complete proof as `output/formalize/<session_id>.proof.lean`.

**Exit codes for `formalize_cli.py`:**
- `0` — Complete (`HEADER_VERIFIED` in skeleton mode or `COMPLETE` in `--full` mode)
- `3` — Paused (`AWAITING_USER_CLARIFICATION`; session saved under `output/sessions/<session_id>.json`)
- `1` — Error (missing file, parse/verification error, or invalid arguments)

### 4. Phase 4 — Bidirectional Sync & Local HTTP Server

**CLI incremental sync:**
```bash
# Initialize linked workspace
python3 lean_extractor/src/sync_cli.py init \
  --lean-file lean_extractor/examples/01_logic.lean \
  --workspace-id ws_demo

# Apply an edit on either side (exit 0 synced, 3 awaiting clarification/conflict)
python3 lean_extractor/src/sync_cli.py edit-lean ws_demo --file updated.lean
python3 lean_extractor/src/sync_cli.py edit-human ws_demo --file updated.md

# Audit disclosure & rollback if needed
python3 lean_extractor/src/sync_cli.py roundtrip-check ws_demo
python3 lean_extractor/src/sync_cli.py rollback ws_demo 1
```

**Zero-dependency HTTP API server (`ThreadingHTTPServer`):**
```bash
python3 lean_extractor/src/server.py --host 127.0.0.1 --port 8765 --backend none
```

Use `--backend none` for offline deterministic output. Use `--backend openai` or `--backend gemini` only after configuring the matching provider credentials below.

### 5. Web Frontend

The repository includes a dependency-free static frontend in [`frontend/`](frontend/). It provides the main proof workbench UI for Lean → Human translation, Human → Lean clarification, style profile editing, recent sessions, and the Phase 4 sync entry point. It talks to the local HTTP API above and keeps LLM credentials server-side.

Start the API server in **Terminal 1** from the repository root:

```bash
python3 lean_extractor/src/server.py \
  --host 127.0.0.1 \
  --port 8765 \
  --backend none
```

For OpenAI-compatible refinement, configure the provider in the same terminal before starting the server:

```bash
export OPENAI_API_KEY="your-new-key"
export OPENAI_BASE_URL="https://api.openai.com/v1"
export OPENAI_MODEL="gpt-4o-mini"

python3 lean_extractor/src/server.py \
  --host 127.0.0.1 \
  --port 8765 \
  --backend openai
```

The backend calls `${OPENAI_BASE_URL}/chat/completions`. The key must be issued by the same provider as `OPENAI_BASE_URL`.

Check the backend before opening the UI:

```bash
curl http://127.0.0.1:8765/api/health
```

The expected response contains `"status": "ok"`.

Serve the frontend in **Terminal 2** from the repository root:

```bash
python3 -m http.server 4173 --directory frontend
```

Open <http://127.0.0.1:4173> in a browser. Use `--backend openai` or `--backend gemini` for LLM-backed refinement after configuring the corresponding server-side environment variables.

The frontend routes API calls to `http://127.0.0.1:8765` when it is served from the static server. If port `4173` is busy, use another port:

```bash
python3 -m http.server 4174 --directory frontend
```

Then open <http://127.0.0.1:4174>. The backend remains on port `8765`.

The frontend can also be opened as static files for visual review without the API server. In that mode, sample content and UI interactions remain available, while translation, formalization, and style persistence show an API-unavailable message.

### 6. Troubleshooting the local servers

**Port already in use**

```bash
lsof -nP -iTCP:8765 -sTCP:LISTEN
lsof -nP -iTCP:4173 -sTCP:LISTEN
kill <PID>
```

**Frontend returns `404` or `501` for `/api/*`**

The frontend is being served by Python’s static server, which cannot handle API requests. Keep `python3 -m http.server` on port `4173` and run `server.py` separately on port `8765`. Hard refresh the browser after frontend changes.

**Frontend page returns `404 File not found`**

The `frontend` directory argument is relative to the terminal’s current directory. Start the static server from the repository root (the directory containing this `README.md`), or change to that directory first. If you started it from `lean_extractor/`, Python will look for a nonexistent `lean_extractor/frontend/` directory.

**Translation returns `503`**

Build the Lean extractor from `lean_extractor/` with `lake build`, then restart `server.py`.

**Translation returns deterministic fallback**

The Lean extraction succeeded, but LLM refinement failed or failed fidelity validation. If the reason is `401 Unauthorized`, revoke the exposed or invalid key, create a replacement, verify it directly with the provider, and restart the backend from the same terminal where the environment variables were set.

**Human → Lean returns `404`**

Restart `server.py` after pulling the latest code. The browser workbench uses `POST /api/formalize` to clarify the statement, synthesize a full proof, and verify it. The session API also exposes `/api/formalize/start`, `/answer`, and `/synthesize` for stepwise workflows.

### 7. Run Unit & Benchmark Tests (No Lean or API Key Required)

```bash
python3 -m unittest discover -s tests -v
```

---

## Project Layout

```text
.
├── README.md
├── FRONTEND_HANDOFF.md           # Full JSON contracts & UI integration guide
├── frontend/                     # Dependency-free browser workbench
│   ├── index.html                # Application shell and proof workflow markup
│   ├── styles.css                # Responsive visual system and editor surfaces
│   └── app.js                    # UI state, API calls, and keyboard interactions
├── requirements.txt              # Python/Lean prerequisites & env vars (zero pip deps)
├── benchmarks/
│   ├── phase2_gap_suite/         # Incomplete & complete statement benchmarks
│   ├── phase3_synthesis_suite/   # Adversarial anti-cheat & triage cases
│   └── phase4_sync_suite/        # Cosmetic, conflict, drift & concurrency cases
├── tests/
│   ├── test_phase2_3.py          # Phase 1 regression + Phase 2/3 tests (11 tests)
│   └── test_phase4.py            # Phase 4 sync & HTTP API tests (7 tests)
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
        ├── formalize_cli.py      # Phase 2/3 CLI (Human -> Lean)
        ├── sync_ir.py            # Phase 4 SyncWorkspace schemas & semantic hashing
        ├── sync_diff.py          # Deterministic diff, 3-way conflicts & splicing
        ├── sync_engine.py        # Incremental sync, stale-gap invalidation & rollback
        ├── sync_cli.py           # Phase 4 CLI (init/edit/resolve/rollback/roundtrip)
        └── server.py             # Stdlib ThreadingHTTPServer API for Phases 1–4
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
├── sync/<workspace_id>.json           # Phase 4: linked SyncWorkspace & snapshots
└── env_index/<cache>.sqlite           # Phase 3: cached SQLite FTS5 declaration index
```

---

## Further Reading

- **[FRONTEND_HANDOFF.md](FRONTEND_HANDOFF.md)** — UI layout, session state machine, exit codes, and complete JSON contracts for frontend integration.
- **[lean_extractor/lean_extractor_guide.md](lean_extractor/lean_extractor_guide.md)** — Lean 4 `v4.37.1` implementation notes and Phase 1 gotchas.
- **[lean_proof_translator_outline.md](lean_proof_translator_outline.md)** — High-level program design outline.
