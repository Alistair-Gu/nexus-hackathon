theorem zero_add_demo (n : Nat) : 0 + n = n := by
  induction n with
  | zero => rfl
  | succ k ih =>
    calc
      0 + (k + 1) = (0 + k) + 1 := rfl
      _ = k + 1 := by rw [ih]

theorem add_assoc_demo (a b c : Nat) : (a + b) + c = a + (b + c) := by
  induction c with
  | zero => rfl
  | succ k ih =>
    rw [Nat.add_succ, Nat.add_succ, ih, Nat.add_succ]

theorem double_eq_add_self (n : Nat) : 2 * n = n + n := by
  have h : 2 * n = n + n := by
    omega
  exact h
