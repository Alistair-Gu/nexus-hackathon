theorem id_term (P : Prop) : P → P := fun h => h

theorem compose_term (P Q R : Prop) (f : P → Q) (g : Q → R) : P → R :=
  fun hp => g (f hp)

theorem compose_tactic (P Q R : Prop) (f : P → Q) (g : Q → R) : P → R := by
  intro hp
  apply g
  apply f
  exact hp
