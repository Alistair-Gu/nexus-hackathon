# Project Structure

```text
.
├── README.md                         # Setup, usage, and project overview
├── FRONTEND_HANDOFF.md               # HTTP API contracts and UI integration guide
├── lean_proof_translator_outline.md  # High-level design outline
├── requirements.txt                  # Runtime/toolchain notes; no pip dependencies
├── .github/workflows/tests.yml       # Python benchmarks/tests and Lean build CI
├── benchmarks/                       # Phase 2, 3, and 4 JSONL benchmark cases
│   ├── run_benchmarks.py             # JSONL benchmark and regression-test runner
│   ├── phase2_gap_suite/
│   ├── phase3_synthesis_suite/
│   └── phase4_sync_suite/
├── frontend/                         # Static browser workbench
│   ├── index.html                    # Workbench and sync workspace markup
│   ├── app.js                        # UI state and calls to the local API
│   ├── styles.css                    # Layout and visual styles
│   ├── favicon.svg                    # Browser tab icon
│   ├── server.py                     # Alternate local API server
│   └── test_server.py                # Frontend server tests
├── lean_extractor/                   # Lean extractor and Python translation backend
│   ├── Extract.lean                  # Lean InfoTree proof extraction
│   ├── EnvIndex.lean                 # Lean declaration index export
│   ├── lakefile.lean                 # Lean build configuration
│   ├── lean-toolchain                # Pinned Lean version
│   ├── examples/                     # Lean input examples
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
├── output/                           # Tracked style profile; other files are ignored runtime data
│   └── style/profile.json            # Canonical editable style profile
└── tests/                            # Backend regression and API tests
    ├── test_mathlib_support.py
    ├── test_phase2_3.py
    └── test_phase4.py
```

Lean build products (`lean_extractor/.lake/`) and Python bytecode caches are generated locally and ignored by Git.

## Workflow at a glance

The workbench supports two translation directions and a separate linked-sync workflow:

Unless noted otherwise, Python files below are in `lean_extractor/src/`.
`server.py` routes and orchestrates API requests; `frontend/app.js` handles browser UI actions.
The Human → Lean branch shows the staged API flow; the browser currently uses the
compatibility `POST /api/formalize` route described below.

```mermaid
flowchart TD
    A([Open workbench]) --> B{Choose workflow}

    B -->|Lean to Human| C["Submit Lean source<br/>UI: frontend/app.js"]
    C --> D["POST /api/translate<br/>server.py → lean_runner.py → ir_builder.py<br/>→ lowerer.py → refiner.py"]
    D --> E["Show human proof and linked Lean source<br/>UI: frontend/app.js"]
    E --> F{Change mode or style?}
    F -->|Yes| G["POST /api/refine<br/>server.py → refiner.py"]
    G --> E
    F -->|No| Z([Done])

    B -->|Human to Lean| H["Submit human proof or LaTeX<br/>UI: frontend/app.js"]
    H --> I["POST /api/formalize/start<br/>server.py → human_parser.py<br/>→ clarification_engine.py / gap_detector.py"]
    I --> J{Blocking gaps open?}
    J -->|Yes| K["Show clarification prompts<br/>UI: frontend/app.js"]
    K --> L["POST /api/formalize/:id/answer<br/>server.py → clarification_engine.py"]
    L --> I
    J -->|No| M["Build and verify locked theorem header<br/>skeleton_synthesizer.py → lean_runner.py"]
    M --> N{Header verified?}
    N -->|No| O["Show diagnostics and editable replacement header<br/>UI: frontend/app.js"]
    O -->|Approve edited header| M
    O -->|Revise original statement| H
    N -->|Yes| P["Show Lean skeleton<br/>UI: frontend/app.js"]
    P --> Q{Generate full proof?}
    Q -->|No| Z
    Q -->|Yes| R["POST formalize synthesize endpoint<br/>server.py → repair_loop.py → proof_synthesizer.py"]
    R --> S["Verify proof with Lean<br/>lean_runner.py via repair_loop.py"]
    S --> T{Proof verified?}
    T -->|Yes| U["Show complete proof<br/>UI: frontend/app.js"]
    U --> Z
    T -->|Mechanical error| V["Bounded mechanical repair<br/>repair_loop.py / error_triage.py"]
    V --> S
    T -->|Semantic error| W["Show clarification or diagnostics<br/>clarification_engine.py; UI: frontend/app.js"]
    W --> I

    B -->|Keep both sides in sync| X["Create or reopen sync workspace<br/>server.py → sync_engine.py / sync_ir.py"]
    X --> Y["Edit, resolve conflicts or gaps,<br/>audit roundtrip, or restore snapshot<br/>server.py → sync_engine.py / sync_diff.py"]
    Y --> X
```

### Phase 4 Sync Workspace Workflow

The overview above compresses workspace actions into a loop. This detail shows how the same workspace is loaded, updated, and reused until the user leaves:

```mermaid
flowchart TD
    A([Open Sync view]) --> B{Saved workspace ID?}
    B -->|Yes| C["Load workspace from API<br/>server.py → sync_ir.py"]
    B -->|No| D[Enter Lean source and optional explanation]
    C --> E{Workspace found?}
    E -->|No| D
    E -->|Yes| G[Render workspace, version, and alerts]
    D --> F["POST /api/sync/init<br/>server.py → sync_engine.py"]
    F --> H[Save active workspace ID locally]
    H --> G

    G --> I{Choose action}
    I -->|Edit either side| J["POST edit<br/>server.py → sync_engine.py / sync_diff.py"]
    J --> K{HTTP 409 version conflict?}
    K -->|Yes| L[Reload latest version<br/>Ask user to reapply edit]
    L --> I
    K -->|No| M[Render returned workspace]
    I -->|Resolve conflict or gap| N["Submit explicit resolution<br/>server.py → sync_engine.py"]
    I -->|Accept or dismiss style suggestion| O["Submit explicit choice<br/>server.py → style_memory.py"]
    N --> M
    O --> M
    I -->|Run audit| P["GET roundtrip report<br/>server.py → sync_engine.py"]
    P --> Q[Show audit results<br/>Keep workspace open]
    Q --> I
    I -->|Rollback| R["POST selected snapshot version<br/>server.py → sync_engine.py"]
    R --> M
    M --> I
    I -->|Refresh| C
    I -->|Leave| S([Workspace remains persisted])
```

## Backend capabilities without a dedicated frontend control

The primary backend (`lean_extractor/src/server.py`) has a resumable Human → Lean session flow at `POST /api/formalize/start`, `POST /api/formalize/{id}/answer`, and `POST /api/formalize/{id}/synthesize`. The browser instead uses the compatibility `POST /api/formalize` route, which performs the workflow in one request. The staged endpoints are not called directly by the UI.


