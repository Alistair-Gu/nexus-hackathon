theorem add_zero_demo (n : Nat) : n + 0 = n := by
  induction n with
  | zero => rfl
  | succ k ih => simp [ih]

theorem with_sorry_demo (P : Prop) : P := by
  sorry
