-- Import fixture for Mathlib module detection. Not built without a Mathlib project.
module

public import Mathlib.Algebra.Star.Basic
meta import Mathlib.Tactic.Ring
public meta import Mathlib.Data.Real.Basic
import all Mathlib.Algebra.Ring.CharZero

@[expose] public section

theorem mathlib_basic_true : True := by
  trivial
