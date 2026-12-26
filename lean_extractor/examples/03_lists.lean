theorem reverse_append_length {α : Type} (xs ys : List α) :
    (xs ++ ys).length = xs.length + ys.length := by
  induction xs with
  | nil =>
    simp
  | cons x rest ih =>
    simp [ih, Nat.add_assoc, Nat.add_comm]

theorem map_id_demo {α : Type} (xs : List α) :
    xs.map (fun x => x) = xs := by
  induction xs with
  | nil => rfl
  | cons x rest ih =>
    simp [ih]
