axiom my_custom_assumption : ∀ (n : Nat), n = n

theorem uses_custom_axiom (n : Nat) : n = n := by
  exact my_custom_assumption n

theorem partial_proof (n : Nat) : n + 0 = n ∧ 0 + n = n := by
  constructor
  · rfl
  · sorry

theorem admits_false (P : Prop) : P := by
  admit
