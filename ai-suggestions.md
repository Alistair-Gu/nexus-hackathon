# AI suggestions

You already have a **strong hackathon differentiator**: instead of wrapping an LLM in a chat box, you built a zero-dependency Lean 4 ↔ Human proof workbench with real `InfoTree` extraction, header-locking, anti-`sorry` guardrails, SQLite FTS5 symbol search, and 3-way incremental sync. Judges usually reward that kind of technical rigor **if they can see it clearly and it never breaks live**.

Here are the highest-ROI improvements, ranked by impact vs. effort:

---

## 1. Make your best backend features visible (Biggest Score Jump)

Right now, your most impressive Phase 2/3 engineering is hidden behind unused API routes:
- **Wire the UI to the staged `/api/formalize/start` → `/answer` → `/synthesize` flow** instead of the one-shot compatibility `POST /api/formalize` route. That lets judges actually see:
  - **`HEADER_VERIFIED` skeleton preview** with locked theorem headers
  - **Structured gap answers** (`allow_sorry`, `supply_lemma`, `add_axiom`)
  - **Live pipeline states** (`GAP_DETECTION` → `HEADER_VERIFICATION` → `BODY_SYNTHESIS` → `AUTO_REPAIRING` → `COMPLETE`)
  - **`trace_map` cross-highlighting** (click a sentence in English, highlight the corresponding Lean span and vice versa)
- **Add a 2-second "Trust Strip" in the UI** summarizing your invariants on every result:
  `Lean 4.37.1 Verified` · `Header Locked` · `0 Unapproved sorry` · `Standard Axioms Only` · `Trace Links: N/N`
  Right now those guardrails live in backend JSON/code; surfacing them visually instantly differentiates you from generic AI proof tools.

---

## 2. Eliminate live-demo failure modes (Reliability = Score)

Fix the few remaining bugs that can embarrass you during Q&A or if a judge types their own input:
- **Fix Sync editing traps:**
  - `sync_diff.py:98` strips `by` from identifier prefixes (`by_contra` → `_contra`).
  - `MD_THM_HEAD_RE` (`sync_diff.py:19-22`) splits on *any* `##+` heading (so `### Proof` breaks a theorem into two blocks), and the fallback name `"draft_thm_1"` appends a brand-new theorem instead of editing the existing one.
  - `apply_lean_edit` (`sync_engine.py:402-442`) splices broken Lean code into the baseline on failed verification and never clears `verification_failed` once fixed.
- **Prevent LSP hangs during live demos:** Drain `stderr`, add startup/stdin locks, and reset document state after restarts in `lean_extractor/src/lean_repl.py`.
- **Fix obvious UI glitches judges notice immediately:**
  - Clear `proofflow_sync_workspace_id` on 404 (`app.js:1538-1552`) so the Cancel button stops looping.
  - Stop saving uploaded `.md`/`.tex` proofs into the Lean `sessions` list (`app.js:2112-2164`) where reopening puts them in `leanInput`.
  - Keep the user in Edit mode after Sync refreshes (`app.js:1624-1626`), preserve the `<span>→</span>` icon inside action buttons on click, and fix `#copyLeanButton` sitting in the Justification header while copying `leanInput`.
  - Remove or repurpose the `#docsButton` stub toast.
- **Patch the two remaining high-visibility security issues** (judges inspecting the repo often grep for `innerHTML`, `CORS`, and path traversal):
  - Escape HTML in `renderHumanMarkdown()`, `formatHumanInline()`, and `renderSyncAlerts()` (`app.js:1649-1756, 1859`).
  - Validate `session_id` / `workspace_id` against traversal and restrict `Origin` + `Content-Type: application/json` in `lean_extractor/src/server.py`.

---

## 3. Add *measured* proof that it works (Credibility)

Judges discount "we have benchmarks" if the suite mostly tests mocks or metadata stubs:
- **Turn the Phase 3/4 benchmarks into real numbers:** `phase3_synthesis` (5) and `phase4_sync` (7) are currently descriptor stubs mapped to existing `unittest` methods. Add a compact results table to `README.md` and your slides:
  - Gap detection precision/recall (e.g., 100% on `incomplete_cases.jsonl`, 0 false blocks on `complete_cases.jsonl`)
  - Anti-cheat block rate (unapproved `sorry`, custom `axiom`, mutated header)
  - Warm LSP vs. cold `lake env lean` verification latency (ms)
  - Multi-theorem sync: untouched theorems skipped & comments preserved
- **Add 1 real end-to-end Lean test** (no mocks) on a small file like `01_logic.lean` in CI's Lean job — showing the Python backend, `extract`, and Lean compiler actually agree.
- **Run `python3 benchmarks/run_benchmarks.py` locally and add a CI badge** at the top of `README.md`.

---

## 4. Nail the 3-minute demo & submission polish

- **Script a 3-act escalating demo** with **one-click sample buttons** right in the UI (and verify all 3 work cleanly with `--backend none` as your safety net if Wi-Fi/LLM APIs flake):
  1. **Trustworthy Lean → Human:** Translate a theorem with `sorry` or a custom axiom, switch `concise` ↔ `standard` ↔ `annotated`, tweak the Style Memory, and show the validator refusing to hide `sorry`.
  2. **"Ask, Don't Assume" Human → Lean:** Paste an underspecified proof (e.g., division without `b ≠ 0` or untyped variable) → show it **pause and ask** → answer → verify the locked header → synthesize a complete Lean proof.
  3. **Incremental Bidirectional Sync:** Edit one theorem (show the second theorem and comments stay untouched) → trigger a 3-way conflict → resolve explicitly → run `roundtrip-check` → demonstrate rollback.
- **Add a single `start.sh` launcher** (starts `server.py` + static frontend together and prints the URL) — judges who try to run your project shouldn't need two terminals.
- **Put a 60–90 second demo GIF/video and a crisp problem-solution diagram at the top of `README.md`**, keeping the "Quick Start" below it. Most judges spend <1 minute scanning a repo before deciding how deeply to engage.
- **Add a 1-slide "Why this beats a naive LLM wrapper"** comparison:

| Capability | Naive LLM Wrapper | ProofFlow |
| --- | --- | --- |
| Silent assumptions | Guesses types & `b ≠ 0` | Pauses & asks deterministically |
| Fake proofs | Sneaks in `sorry` / alters statement | Header-locked & `sorry`/axiom-audited |
| Traceability | Unverified prose blob | `InfoTree` spans + `ir_refs` validator |
| Edits | Rewrites whole file, loses comments | 3-way diff, span splice, conflict pause, rollback |
| Dependencies | Heavy stack | Zero pip/npm deps, local-first |

---

### If you have limited time, do just these 3:
1. (implemented)~~Fix the sync demo bugs (`by_contra`, `### Proof`, `apply_lean_edit` baseline) + XSS escaping in `app.js`.~~
2. Add the **Trust Strip** + one-click demo buttons (and expose the `HEADER_VERIFIED` skeleton if time allows).
3. Add a **60s demo video + benchmark numbers table** at the top of `README.md` and a `start.sh` script.

If you want, I can knock out any of these right now — e.g., the remaining `app.js` XSS + sync bugs, the `start.sh` launcher, or a Trust Strip in the UI.

