# Project Structure

```text
.
├── README.md                         # Setup, usage, and project overview
├── FRONTEND_HANDOFF.md               # HTTP API contracts and UI integration guide
├── lean_proof_translator_outline.md  # High-level design outline
├── requirements.txt                  # Runtime/toolchain notes; no pip dependencies
├── benchmarks/                       # Phase 2, 3, and 4 JSONL benchmark cases
│   ├── phase2_gap_suite/
│   ├── phase3_synthesis_suite/
│   └── phase4_sync_suite/
├── frontend/                         # Static browser workbench
│   ├── index.html                    # Workbench and sync workspace markup
│   ├── app.js                        # UI state and calls to the local API
│   ├── styles.css                    # Layout and visual styles
│   ├── server.py                     # Alternate local API server
│   └── test_server.py                # Frontend server tests
├── lean_extractor/                   # Lean extractor and Python translation backend
│   ├── Extract.lean                  # Lean InfoTree proof extraction
│   ├── EnvIndex.lean                 # Lean declaration index export
│   ├── lakefile.lean                 # Lean build configuration
│   ├── lean-toolchain                # Pinned Lean version
│   ├── examples/                     # Lean input examples
│   ├── output/style/                 # Extractor style profile data
│   └── src/
│       ├── server.py                 # Local HTTP API for the browser workbench
│       ├── cli.py, lean_runner.py    # Lean-to-human extraction entry points
│       ├── ir_builder.py, lowerer.py, refiner.py, validator.py
│       │                              # Proof IR, English output, and fidelity checks
│       ├── draft_ir.py, human_parser.py, gap_detector.py
│       │                              # Human-to-Lean parsing and clarification
│       ├── skeleton_synthesizer.py, proof_synthesizer.py, repair_loop.py
│       │                              # Lean generation, verification, and repair
│       ├── sync_ir.py, sync_diff.py, sync_engine.py
│       │                              # Bidirectional sync state and operations
│       ├── formalize_cli.py, sync_cli.py
│       │                              # Command-line workflows
│       └── remaining modules         # LLM client, Lean LSP, style, and error handling
├── output/                           # Tracked example/session and runtime outputs
│   ├── formalize/
│   ├── sessions/
│   ├── style/
│   └── sync/
└── tests/                            # Backend regression and API tests
    ├── test_phase2_3.py
    └── test_phase4.py
```

Lean build products (`lean_extractor/.lake/`) and Python bytecode caches are generated locally and ignored by Git.

## Backend capabilities without a dedicated frontend control

The primary backend (`lean_extractor/src/server.py`) has a resumable Human → Lean session flow at `POST /api/formalize/start`, `POST /api/formalize/{id}/answer`, and `POST /api/formalize/{id}/synthesize`. The browser instead uses the compatibility `POST /api/formalize` route, which performs the workflow in one request. The staged endpoints are not called directly by the UI.

`GET /api/env/search` provides declaration/lemma search, and `POST /api/refine` rerenders an existing lowered proof without rerunning Lean extraction; neither is called by the browser. The alternate `frontend/server.py` additionally implements `POST /api/validate`, but the browser does not call it (the primary `/api/formalize` route validates generated proofs server-side). That alternate server does not implement the sync API. The sync workspace and style endpoints on the primary backend are integrated into the UI.
