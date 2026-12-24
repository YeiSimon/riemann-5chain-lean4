/-!
  Elementary prime number theory spine for `riemann-5chain-lean4`.
  Pure Lean 4.33.1 Core — zero Mathlib, zero `sorry`, zero `native_decide`.
-/

namespace Riemann5Chain.Primes

/-- Definition of a prime natural number: `p ≥ 2` with only trivial divisors `1` and `p`. -/
def IsPrime (p : Nat) : Prop :=
  2 ≤ p ∧ ∀ d : Nat, d ∣ p → d = 1 ∨ d = p

/-- Factorial function `n!`. -/
def fact : Nat → Nat
  | 0 => 1
  | n + 1 => (n + 1) * fact n

theorem fact_pos : ∀ n : Nat, 1 ≤ fact n
  | 0 => by decide
  | n + 1 => by
      have ih : 1 ≤ fact n := fact_pos n
      unfold fact
      exact Nat.mul_le_mul (Nat.succ_le_succ (Nat.zero_le n)) ih

/-- Every integer `k` with `1 ≤ k ≤ n` divides `n!`. -/
theorem dvd_fact : ∀ {k n : Nat}, 1 ≤ k → k ≤ n → k ∣ fact n
  | k, 0, hk, hkn => by omega
  | k, n + 1, hk, hkn => by
      unfold fact
      cases Nat.eq_or_lt_of_le hkn with
      | inl heq =>
        subst heq
        exact Nat.dvd_mul_right (n + 1) (fact n)
      | inr hlt =>
        have hle : k ≤ n := Nat.le_of_lt_succ hlt
        exact Nat.dvd_trans (dvd_fact hk hle) (Nat.dvd_mul_left (fact n) (n + 1))

/-- Key bridging lemma for Euclid's theorem: no integer `2 ≤ p ≤ n` divides `n! + 1`. -/
theorem not_dvd_fact_succ {p n : Nat} (hp : 2 ≤ p) (hpn : p ≤ n) :
    ¬ (p ∣ fact n + 1) := by
  intro hdiv
  have h1 : p ∣ fact n := dvd_fact (by omega) hpn
  have h2 : p ∣ 1 := (Nat.dvd_add_right h1).mp hdiv
  have hle : p ≤ 1 := Nat.le_of_dvd (by decide) h2
  omega

/-- Every integer `m ≥ 2` has at least one prime divisor. -/
theorem exists_prime_factor (m : Nat) (hm : 2 ≤ m) :
    ∃ p : Nat, IsPrime p ∧ p ∣ m :=
  Nat.strongRecOn (motive := fun k => 2 ≤ k → ∃ p : Nat, IsPrime p ∧ p ∣ k) m
    (fun k ih hk =>
      match Classical.em (IsPrime k) with
      | Or.inl hp => ⟨k, hp, Nat.dvd_refl k⟩
      | Or.inr hnp =>
          let hex : ∃ d : Nat, d ∣ k ∧ d ≠ 1 ∧ d ≠ k :=
            Classical.byContradiction fun h =>
              hnp ⟨hk, fun d hd =>
                Classical.byContradiction fun hne =>
                  h ⟨d, hd,
                     fun h1 => hne (Or.inl h1),
                     fun h2 => hne (Or.inr h2)⟩⟩
          let ⟨d, hd, hd1, hdk⟩ := hex
          have hd0 : d ≠ 0 := by
            intro h0
            subst h0
            have hk0 : k = 0 := Nat.eq_zero_of_zero_dvd hd
            omega
          have hd_ge2 : 2 ≤ d := by omega
          have hd_le : d ≤ k := Nat.le_of_dvd (by omega) hd
          have hd_lt : d < k := by omega
          let ⟨p, hp, hpd⟩ := ih d hd_lt hd_ge2
          ⟨p, hp, Nat.dvd_trans hpd hd⟩)
    hm

/-- Euclid's Theorem: there are infinitely many primes (`∀ n, ∃ p > n, IsPrime p`). -/
theorem infinitude_of_primes (n : Nat) : ∃ p : Nat, n < p ∧ IsPrime p := by
  have hge2 : 2 ≤ fact n + 1 := Nat.succ_le_succ (fact_pos n)
  let ⟨p, hp, hdiv⟩ := exists_prime_factor (fact n + 1) hge2
  refine ⟨p, ?_, hp⟩
  apply Classical.byContradiction
  intro hnot
  have hle : p ≤ n := by omega
  exact not_dvd_fact_succ hp.1 hle hdiv

/-- Counterexample falsifying "Euler's polynomial `n² + n + 41` is prime for all `n`". -/
theorem euler_poly_40_composite :
    ∃ k : Nat, 1 < k ∧ k < 40 * 40 + 40 + 41 ∧ k ∣ (40 * 40 + 40 + 41) := by
  refine ⟨41, by decide, by decide, ?_⟩
  exact ⟨41, by decide⟩

end Riemann5Chain.Primes
