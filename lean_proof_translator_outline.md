# Bidirectional Lean 4 ↔ Human Proof Translator — Program Outline

A design outline for a bidirectional translator between Lean 4 and natural-language proofs built around a strict **no-silent-assumptions** constraint: whenever types, domains, or hypotheses are missing or ambiguous, the program pauses and asks the user rather than guessing.

## 1. System Architecture & Shared Intermediate Representation (IR)

Instead of translating raw text directly to raw code, route both directions through a structured **Proof IR** (a JSON/AST representation of definitions, hypotheses, types, proof steps, and open obligations).

- **Inputs & Outputs:** Lean 4 source files (`.lean`) on one side; Markdown/LaTeX or plain-English proofs on the other.
- **State Machine:** `Parsing` → `Gap Detection` → `Awaiting User Clarification` → `Synthesis` → `Lean Verification` → `Complete`.
- **Traceability:** Every node in the IR stores source spans so human sentences map directly to Lean tactic blocks and vice versa.

## 2. Core Modules

### Lean 4 Interface Layer

- **Elaboration & InfoTree Extractor:** Uses Lean 4's metaprogramming API or Language Server Protocol (LSP) to pull elaborated terms, exact types, local contexts, and before/after tactic states—avoiding fragile regex parsing.
- **Verification Runner:** Executes generated Lean code through `lake env lean` (or a persistent REPL process for speed) and captures structured diagnostics (type mismatches, unsolved goals, unknown identifiers).

### Lean → Human-Readable Translator (Informalization)

- **Structural Lowering:** Walks the elaborated AST and tactic states to generate a literal, faithful outline (e.g., `intro h` → "Assume $h$", `induction n` → "Proceed by induction on $n$").
- **Prose Refinement:** Uses an LLM constrained strictly to the lowered outline and IR to smooth phrasing into idiomatic mathematical English without dropping hypotheses or introducing unverified claims.
- **User Proof-Style Memory**: Learns and stores the user's preferred way of structuring proofs (e.g., forward vs. backward exposition, numbered steps vs. flowing paragraphs, explicit lemma signposting, handling of base cases) and preferred wording/notation (e.g., "Fix" vs. "Let", "It suffices to show" vs. "We want to prove"). During prose refinement, the translator applies this profile so English outputs imitate the user's own proving style while remaining strictly bound to the lowered IR
- **Detail Modes:** Supports *concise* (high-level proof sketch), *standard* (textbook proof), and *annotated* (showing exact Lean types and intermediate goals).

### Human Proof → Lean Translator (Autoformalization)

- **Entity & Claim Extractor:** Parses the natural-language input into proposed parameters, ambient types, theorems, lemmas, and step-by-step justifications.
- **Mathlib / Local Environment Resolver:** Searches the user's project and Mathlib declarations to match phrases (e.g., "continuous function," "prime number") to candidate Lean definitions.
- **Code Synthesizer:** Translates the validated IR (only *after* user clarifications are resolved) into Lean 4 syntax and tactics.

### "Ask, Don't Assume" Clarification Engine

This module gates synthesis whenever any required semantic detail is missing or under-specified:

| Gap Category | Example Trigger | User Prompt Presented |
| :--- | :--- | :--- |
| **Missing Type** | "For all $x, y$, $x + y = y + x$" | Specify type for `x`, `y` (e.g., `ℕ`, `ℤ`, `ℝ`, or generic `[AddCommSemigroup α]`) |
| **Implicit Hypothesis** | "$a / b \cdot b = a$" | Confirm whether to add hypothesis `(hb : b ≠ 0)` or assume a field |
| **Ambiguous Definition** | "Let $G$ be a group of order $n$" | Confirm whether `G` should be `Finite`, `Fintype`, or carry `[Group G] [Fintype G]` |
| **Multiple Mathlib Matches** | "Bounded sequence" | Pick between candidate definitions (e.g., `Bornology.IsBounded` vs. `∃ M, ∀ n, ...`) |
| **Unjustified Step** | "Clearly this converges" | Choose to supply the missing lemma/argument, mark it as `sorry`, or add it as an axiom |

- **Enforcement Mechanism:** Prompt the LLM with structured JSON schemas where every unbound variable or unverified claim must carry either a verified source citation or a `gap` flag. A deterministic validator blocks Lean generation while any `gap` remains unresolved.
- **Error Triage:** After compilation, separate **mechanical syntax errors** (auto-repaired internally, like missing parentheses or tactic formatting) from **semantic errors** (escalated back to the user as a clarification prompt).

## 3. Design Options & Tech Stack

| Dimension | Available Options |
| :--- | :--- |
| **Orchestrator Language** | Python or TypeScript (Node) |
| **Lean 4 Integration** | Metaprogramming API or LSP; persistent REPL wrapper vs. `lake env lean` |
| **Frontend / Interface** | VS Code extension (side-by-side with Lean InfoView), web app (sidebar with browsing history + two-pane main layout: `Human Proof` | `Clarifications / Missing Info` / `Verified Lean 4`); after the user confirms all clarifications and missing details, the clarification panel collapses into an expander, and the verified Lean 4 code fills its original position, or CLI tool (for early MVP) |
| **Human-Readable Input Format** | Markdown/LaTeX or plain-English proofs |
| **Lean → Human Detail Modes** | Concise (high-level sketch), Standard (textbook proof), Annotated (exact Lean types & intermediate goals) |
| **Session & Style Storage** | User Proof-Style Memory: Learns and stores the user's preferred way of structuring proofs (e.g., forward vs. backward exposition, numbered steps vs. flowing paragraphs, explicit lemma signposting, handling of base cases) and preferred wording/notation (e.g., "Fix" vs. "Let", "It suffices to show" vs. "We want to prove"). During prose refinement, the translator applies this profile so English outputs imitate the user's own proving style while remaining strictly bound to the lowered I
## 4. Phased Roadmap

1. **Phase 1 — Lean → Human MVP:** Connect to Lean 4's InfoTree/REPL, extract theorem signatures and tactic states, and output traceable English proofs for self-contained Lean files.Add initial User Proof-Style Memory (editable preference rules stored in the sidecar/profile)
2. **Phase 2 — Gap-Detecting Human → Lean Skeleton:** Parse short natural-language statements, run the deterministic gap checker, present type/hypothesis prompts via CLI or simple UI, and emit verified Lean *theorem headers* (with `sorry` bodies).
3. **Phase 3 — Full Proof Synthesis & Repair Loop:** Add Mathlib lookup, tactic-level proof body generation, and automatic separation of syntax fixes vs. user-facing semantic questions.
4. **Phase 4 — Bidirectional Sync & Polish:** Keep both views linked so edits on either side trigger incremental re-checking and targeted clarification prompts rather than full re-translation.

## 5. Key Engineering Guardrails

- **Never hide `sorry` or extra assumptions:** Highlight any remaining placeholders or user-approved axioms prominently in the final output.
- **Style imitation must preserve fidelity**: User Proof-Style Memory may reshape tone, paragraphing, and connective phrasing, but the validator must ensure it never drops hypotheses, weakens quantifiers, or introduces unverified claims from the IR.
- **Benchmarking:** Test against a small paired suite of statements where types/hypotheses are deliberately omitted (verifying the tool *asks* instead of guessing) alongside complete proofs.
- **Latency Management:** Cache Mathlib symbol embeddings and keep a warm Lean process running; running `lake build` cold per interaction will make the clarification loop feel sluggish.
