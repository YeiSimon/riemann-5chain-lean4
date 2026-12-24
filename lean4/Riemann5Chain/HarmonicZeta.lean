/-!
  Partial sums of the harmonic series `H(n) = ∑_{k=1}^n 1/k` (the `s = 1` boundary of `ζ(s)`).
  Pure Lean 4.33.1 Core — zero Mathlib, zero `sorry`, zero `native_decide`.
-/

namespace Riemann5Chain.HarmonicZeta

/-- Partial sum `H(n) = ∑_{k=1}^n 1/k`. -/
def harmonic : Nat → Rat
  | 0 => 0
  | n + 1 => harmonic n + (1 : Rat) / ((n + 1 : Nat) : Rat)

private theorem rat_eq_of_mul_eq_right {a b c : Rat} (hc : c ≠ 0) (h : a * c = b * c) : a = b := by
  rw [← Rat.mul_one a, ← Rat.mul_inv_cancel c hc, ← Rat.mul_assoc, h, Rat.mul_assoc,
      Rat.mul_inv_cancel c hc, Rat.mul_one]

theorem rat_nat_add_eq (a b c : Nat) (h : a + b = c) : (a : Rat) + (b : Rat) = (c : Rat) := by
  rw [← Rat.natCast_add, h]

theorem rat_nat_mul_eq (a b c : Nat) (h : a * b = c) : (a : Rat) * (b : Rat) = (c : Rat) := by
  rw [← Rat.natCast_mul, h]

theorem rat_mul_div_cancel_nat (a b k : Nat) (hb : (b : Rat) ≠ 0) :
    ((a : Rat) / (b : Rat)) * ((b * k : Nat) : Rat) = ((a * k : Nat) : Rat) := by
  rw [Rat.natCast_mul, Rat.natCast_mul, Rat.div_def, Rat.mul_assoc,
      ← Rat.mul_assoc (b : Rat)⁻¹ (b : Rat), Rat.inv_mul_cancel (b : Rat) hb, Rat.one_mul]

private theorem rat_lt_of_mul_lt_right {a b c : Rat} (hc : 0 < c) (h : a * c < b * c) : a < b := by
  have hci : 0 < c⁻¹ := (Rat.inv_pos).mpr hc
  have hne : c ≠ 0 := Rat.ne_of_gt hc
  have h1 := (Rat.mul_lt_mul_left hci).mpr h
  rw [Rat.mul_comm c⁻¹ (a * c), Rat.mul_assoc, Rat.mul_inv_cancel c hne, Rat.mul_one,
      Rat.mul_comm c⁻¹ (b * c), Rat.mul_assoc, Rat.mul_inv_cancel c hne, Rat.mul_one] at h1
  exact h1

/-- Exact rational identity: `H(3) = 1 + 1/2 + 1/3 = 11/6`. -/
theorem harmonic_3_eq : harmonic 3 = 11 / 6 := by
  apply rat_eq_of_mul_eq_right (by decide : (6 : Rat) ≠ 0)
  have hL : harmonic 3 * 6 = 11 := by
    change ((((0 : Rat) + 1 / ((1 : Nat) : Rat)) + 1 / ((2 : Nat) : Rat)) + 1 / ((3 : Nat) : Rat)) * 6 = 11
    rw [Rat.zero_add, Rat.add_mul, Rat.add_mul]
    have h1 : ((1 : Nat) : Rat) / ((1 : Nat) : Rat) * ((1 * 6 : Nat) : Rat) = ((1 * 6 : Nat) : Rat) :=
      rat_mul_div_cancel_nat 1 1 6 (by decide)
    have h2 : ((1 : Nat) : Rat) / ((2 : Nat) : Rat) * ((2 * 3 : Nat) : Rat) = ((1 * 3 : Nat) : Rat) :=
      rat_mul_div_cancel_nat 1 2 3 (by decide)
    have h3 : ((1 : Nat) : Rat) / ((3 : Nat) : Rat) * ((3 * 2 : Nat) : Rat) = ((1 * 2 : Nat) : Rat) :=
      rat_mul_div_cancel_nat 1 3 2 (by decide)
    change (((1 : Nat) : Rat) / ((1 : Nat) : Rat)) * ((1 * 6 : Nat) : Rat) +
           (((1 : Nat) : Rat) / ((2 : Nat) : Rat)) * ((2 * 3 : Nat) : Rat) +
           (((1 : Nat) : Rat) / ((3 : Nat) : Rat)) * ((3 * 2 : Nat) : Rat) = 11
    rw [h1, h2, h3]
    exact (rat_nat_add_eq 6 3 9 rfl) ▸ (rat_nat_add_eq 9 2 11 rfl)
  have hR : (11 / 6 : Rat) * 6 = 11 := rat_mul_div_cancel_nat 11 6 1 (by decide)
  rw [hL, hR]

/-- `H(3) = 11/6 < 2`. -/
theorem harmonic_3_lt_two : harmonic 3 < 2 := by
  rw [harmonic_3_eq]
  apply rat_lt_of_mul_lt_right (by decide : (0 : Rat) < 6)
  have hL : (11 / 6 : Rat) * 6 = 11 := rat_mul_div_cancel_nat 11 6 1 (by decide)
  have hR : (2 : Rat) * 6 = 12 := rat_nat_mul_eq 2 6 12 rfl
  rw [hL, hR]; decide

/-- Exact rational identity: `H(4) = 1 + 1/2 + 1/3 + 1/4 = 25/12`. -/
theorem harmonic_4_eq : harmonic 4 = 25 / 12 := by
  apply rat_eq_of_mul_eq_right (by decide : (12 : Rat) ≠ 0)
  have hL : harmonic 4 * 12 = 25 := by
    change (harmonic 3 + (1 : Rat) / ((4 : Nat) : Rat)) * 12 = 25
    rw [harmonic_3_eq, Rat.add_mul]
    have h1 : ((11 : Nat) : Rat) / ((6 : Nat) : Rat) * ((6 * 2 : Nat) : Rat) = ((11 * 2 : Nat) : Rat) :=
      rat_mul_div_cancel_nat 11 6 2 (by decide)
    have h2 : ((1 : Nat) : Rat) / ((4 : Nat) : Rat) * ((4 * 3 : Nat) : Rat) = ((1 * 3 : Nat) : Rat) :=
      rat_mul_div_cancel_nat 1 4 3 (by decide)
    change (((11 : Nat) : Rat) / ((6 : Nat) : Rat)) * ((6 * 2 : Nat) : Rat) +
           (((1 : Nat) : Rat) / ((4 : Nat) : Rat)) * ((4 * 3 : Nat) : Rat) = 25
    rw [h1, h2]
    exact rat_nat_add_eq 22 3 25 rfl
  have hR : (25 / 12 : Rat) * 12 = 25 := rat_mul_div_cancel_nat 25 12 1 (by decide)
  rw [hL, hR]

/-- `H(4) = 25/12 > 2` (smallest `N` for which `H(N) > 2`). -/
theorem harmonic_4_gt_two : (2 : Rat) < harmonic 4 := by
  rw [harmonic_4_eq]
  apply rat_lt_of_mul_lt_right (by decide : (0 : Rat) < 12)
  have hL : (2 : Rat) * 12 = 24 := rat_nat_mul_eq 2 12 24 rfl
  have hR : (25 / 12 : Rat) * 12 = 25 := rat_mul_div_cancel_nat 25 12 1 (by decide)
  rw [hL, hR]; decide

end Riemann5Chain.HarmonicZeta
