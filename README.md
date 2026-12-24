# riemann-5chain-lean4

**A 5-Chain Closed-Loop Lean 4.33.1 Verification Engine & SFT JSONL Dataset** covering elementary number theory, the `ζ(1)` harmonic partial sums, Euclid's infinitude of primes, and static detection of circular "conditional bridge" proof traps.

> **Important Scope Disclaimer:** This repository does **NOT** claim to prove the Riemann Hypothesis, P vs NP, or any Millennium Prize Problem. It is an open-source educational/research template showing how to mine **short, verifier-interleaved reasoning trajectories** (inspired by verified Lean 4 data mining such as [waltonfuture/Riemann-8K](https://github.com/waltonfuture/Riemann-8K)) while explicitly catching circular-premise traps that pass `0 sorry` checks.

---

## Why 5 Closed-Loop Chains?

Most formal-math SFT datasets focus heavily on single-shot whole-proof trajectories. This repository demonstrates how to split verified reasoning into **five complementary closed-loop chains**, each live-checked against the real **Lean 4.33.1 Core** kernel (zero Mathlib, zero `sorry`, zero `native_decide`):

| Chain Type | Example Trajectory | Purpose |
| :--- | :--- | :--- |
| **`failure_repair`** | `claim_h3_gt_two` rejected → diagnose `H(3) = 11/6 < 2` → repair to `2 < harmonic 4` | Learn error recovery & backtracking from real compiler output |
| **`falsification`** | Euler polynomial `n² + n + 41` refuted at `n = 40` (`1681 = 41 × 41`) | Actively construct counterexamples before trusting patterns |
| **`lemma_discovery`** | Euclid's theorem with `not_dvd_fact_succ` + necessity ablation (fails when removed) | Discover **load-bearing** bridging lemmas |
| **`tool_interleaved`** | Find smallest `N` with `H(N) > 2`: Turn 1 proves `H(3) < 2`, Turn 2 proves `H(4) > 2` | Keep reasoning short and grounded in external feedback |
| **`abstention_fold`** | Catch circular `{RH : Prop}` / `{PNeqNP : Prop}` traps (`0 sorry` yet circular) & `sorryAx` | Know when to **reject / abstain** instead of trusting misleading green checks |

---

## Data Format (`data/verified_5chains.jsonl`)

Each line is a JSON object with `id`, `chain_type`, `verified`, and `messages` (`system`, `user`, `assistant`). The assistant message interleaves:

```text
<think>...</think>
<tool_call name="lean4_check">...</tool_call>
<verifier_obs>...</verifier_obs>
<belief>...</belief>
<final>...</final>
```

---

## Lean 4.33.1 Core Spine (`lean4/`)

Zero external dependencies (no Mathlib download required). All theorems depend strictly on Lean's standard axioms (`[propext, Classical.choice, Quot.sound]`, or none):

- `lean4/Riemann5Chain/Primes.lean`: `dvd_fact`, `not_dvd_fact_succ`, `exists_prime_factor`, `infinitude_of_primes`, `euler_poly_40_composite`
- `lean4/Riemann5Chain/HarmonicZeta.lean`: `harmonic_3_eq` (`11/6`), `harmonic_3_lt_two`, `harmonic_4_eq` (`25/12`), `harmonic_4_gt_two`
- `lean4/Riemann5Chain/CheckAxioms.lean`: `#print axioms` audit script

## Quickstart

```bash
# 1. Build and audit the pure Lean 4.33.1 spine
cd lean4 && lake build && lake env lean Riemann5Chain/CheckAxioms.lean && cd ..

# 2. Mine all 7 live-verified closed-loop trajectories into JSONL + REPORT.md
python3 scripts/mine_5chains.py

# 3. Run unit tests
pytest -q
```

## License

MIT License — see [`LICENSE`](LICENSE).
