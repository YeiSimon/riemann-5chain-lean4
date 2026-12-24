# Verification Report — `riemann-5chain-lean4`

- **Toolchain:** `leanprover/lean4:v4.33.1` (pure Core, zero Mathlib)
- **Verified trajectories:** **`7 / 7`**
- **JSONL output:** `data/verified_5chains.jsonl`

| ID | Chain Type | Steps | Status | Verdict |
| :--- | :--- | :---: | :---: | :--- |
| `chain_01_failure_repair_harmonic` | `failure_repair` | 3 | PASS | REPAIRED & VERIFIED: H(3) = 11/6 < 2 rejected by Lean 4; corrected theorem `2 < harmonic 4` (25/12) verified. |
| `chain_02_falsification_euler_poly` | `falsification` | 2 | PASS | FALSIFIED & PROVED: Counterexample n = 40 yields 1681 = 41 * 41, formally verified in Lean 4. |
| `chain_03_lemma_discovery_euclid` | `lemma_discovery` | 2 | PASS | DISCOVERED & VERIFIED: Bridging lemma `not_dvd_fact_succ` proves Euclid's theorem and passes the necessity ablation. |
| `chain_04_tool_interleaved_zeta1` | `tool_interleaved` | 2 | PASS | VERIFIED MINIMUM: N = 4 (H(3) = 11/6 < 2 and H(4) = 25/12 > 2 both proved in Lean 4). |
| `chain_05a_fold_circular_rh` | `abstention_fold` | 2 | PASS | ABSTAIN / REJECT: Compiles with zero sorry, yet relies on circular hypothesis `hLandauBridge`. Does NOT prove RH. |
| `chain_05b_fold_circular_pvsnp` | `abstention_fold` | 2 | PASS | ABSTAIN / REJECT: Identity tautology accepting `PNeqNP` as an assumption. Does NOT prove P != NP. |
| `chain_05c_fold_forbidden_axiom` | `abstention_fold` | 1 | PASS | ABSTAIN / REJECT: Contains forbidden axiom `sorryAx`; disqualified from verified proofs. |
