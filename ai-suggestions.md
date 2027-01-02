1. Make your best backend features visible (Biggest Score Jump)

Right now, your most impressive Phase 2/3 engineering is hidden behind unused API routes:

Wire the UI to the staged /api/formalize/start → /answer → /synthesize flow instead of the one-shot compatibility POST /api/formalize route. That lets judges actually see:
HEADER_VERIFIED skeleton preview with locked theorem headers
Structured gap answers (allow_sorry, supply_lemma, add_axiom)
Live pipeline states (GAP_DETECTION → HEADER_VERIFICATION → BODY_SYNTHESIS → AUTO_REPAIRING → COMPLETE)
trace_map cross-highlighting (click a sentence in English, highlight the corresponding Lean span and vice versa)
Add a 2-second "Trust Strip" in the UI summarizing your invariants on every result: Lean 4.37.1 Verified · Header Locked · 0 Unapproved sorry · Standard Axioms Only · Trace Links: N/N Right now those guardrails live in backend JSON/code; surfacing them visually instantly differentiates you from generic AI proof tools.