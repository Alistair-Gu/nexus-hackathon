theorem and_comm_demo (P Q : Prop) : P ∧ Q → Q ∧ P := by
  intro h
  cases h with
  | intro hp hq =>
    constructor
    · exact hq
    · exact hp

theorem or_comm_demo (P Q : Prop) : P ∨ Q → Q ∨ P := by
  intro h
  cases h with
  | inl hp =>
    right
    exact hp
  | inr hq =>
    left
    exact hq

theorem modus_ponens_demo (P Q : Prop) (hpq : P → Q) (hp : P) : Q := by
  apply hpq
  exact hp
