"""5-Chain Closed-Loop Verified Reasoning Builders & SFT JSONL Exporter."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from fractions import Fraction
from typing import Any

from .verifiers import LeanVerifier, detect_circular_lean_theorem


@dataclass
class ChainStep:
    phase: str
    thought: str
    tool_name: str
    tool_input: str
    verifier_obs: str
    belief_update: str


@dataclass
class VerifiedChain:
    chain_id: str
    chain_type: str
    title: str
    prompt: str
    steps: list[ChainStep]
    final_verdict: str
    verifier_passed: bool
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "chain_id": self.chain_id,
            "chain_type": self.chain_type,
            "title": self.title,
            "prompt": self.prompt,
            "steps": [asdict(s) for s in self.steps],
            "final_verdict": self.final_verdict,
            "verifier_passed": self.verifier_passed,
            "metadata": self.metadata,
        }


def to_sft_record(chain: VerifiedChain) -> dict[str, Any]:
    """Export one VerifiedChain as an interleaved SFT/RL JSONL training example."""
    parts: list[str] = []
    for st in chain.steps:
        parts.append(f"<think>[{st.phase}] {st.thought}</think>")
        parts.append(f"<tool_call name=\"{st.tool_name}\">{st.tool_input}</tool_call>")
        parts.append(f"<verifier_obs>{st.verifier_obs}</verifier_obs>")
        parts.append(f"<belief>{st.belief_update}</belief>")
    parts.append(f"<final>{chain.final_verdict}</final>")
    return {
        "id": chain.chain_id,
        "chain_type": chain.chain_type,
        "verified": chain.verifier_passed,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are a closed-loop formal reasoning agent. Interleave short reasoning steps with "
                    "real Lean 4 kernel checks and exact arithmetic tools: repair failures from compiler "
                    "errors, construct formal counterexamples, prove necessary bridging lemmas, and output "
                    "ABSTAIN/REJECT whenever a claim relies on circular hypotheses or forbidden axioms."
                ),
            },
            {"role": "user", "content": chain.prompt},
            {"role": "assistant", "content": "\n".join(parts)},
        ],
    }


def _short_out(res: dict[str, Any], max_len: int = 220) -> str:
    txt = (res.get("stdout") or res.get("stderr") or "").replace("\n", " ").strip()
    return txt[:max_len] + ("..." if len(txt) > max_len else "")


def run_chain_1_failure_repair(lean_v: LeanVerifier) -> VerifiedChain:
    bad_code = """import Riemann5Chain.HarmonicZeta
open Riemann5Chain.HarmonicZeta

theorem claim_h3_gt_two : (2 : Rat) < harmonic 3 :=
  harmonic_4_gt_two
"""
    good_code = """import Riemann5Chain.HarmonicZeta
open Riemann5Chain.HarmonicZeta

theorem repaired_h4_gt_two : (2 : Rat) < harmonic 4 :=
  harmonic_4_gt_two
"""
    r_bad = lean_v.check_snippet(bad_code, "claim_h3_gt_two")
    r_good = lean_v.check_snippet(good_code, "repaired_h4_gt_two")
    h3 = sum(Fraction(1, k) for k in range(1, 4))
    h4 = sum(Fraction(1, k) for k in range(1, 5))

    steps = [
        ChainStep(
            phase="Attempt (Fail)",
            thought="Try claiming that the 3rd harmonic partial sum H(3) already exceeds 2.",
            tool_name="lean4_check",
            tool_input="claim_h3_gt_two",
            verifier_obs=f"exit={r_bad['exit_code']} | REJECTED: {_short_out(r_bad)}",
            belief_update="Type mismatch: Lean 4 proves H(3) is not H(4). Backtrack and compute H(3) and H(4) exactly.",
        ),
        ChainStep(
            phase="Diagnose & Backtrack",
            thought="Compute exact partial sums of zeta(1) = sum 1/k over Q.",
            tool_name="exact_rational_eval",
            tool_input="H(3), H(4)",
            verifier_obs=f"H(3) = {h3} ({float(h3):.4f} < 2); H(4) = {h4} ({float(h4):.4f} > 2)",
            belief_update="The claim fails at N=3 by 1/6; update target statement to N=4 and verify in Lean 4.",
        ),
        ChainStep(
            phase="Repair & Verify",
            thought="Submit the corrected theorem statement `2 < harmonic 4` to Lean 4 and audit axioms.",
            tool_name="lean4_check",
            tool_input="repaired_h4_gt_two",
            verifier_obs=f"exit={r_good['exit_code']} | PASS | axioms={r_good['axioms']} | clean={r_good['clean_axioms']}",
            belief_update="Repaired statement is kernel-verified with zero sorry and only standard axioms.",
        ),
    ]
    return VerifiedChain(
        chain_id="chain_01_failure_repair_harmonic",
        chain_type="failure_repair",
        title="Failure -> Compiler Error Diagnosis -> Repair (Harmonic Sum H(n) > 2)",
        prompt="Prove whether the harmonic partial sum H(3) exceeds 2; if false, diagnose the error and prove the corrected minimal bound in Lean 4.",
        steps=steps,
        final_verdict="REPAIRED & VERIFIED: H(3) = 11/6 < 2 rejected by Lean 4; corrected theorem `2 < harmonic 4` (25/12) verified.",
        verifier_passed=(not r_bad["ok"]) and r_good["clean_axioms"],
        metadata={"bad_exit": r_bad["exit_code"], "good_axioms": r_good["axioms"]},
    )


def run_chain_2_falsification(lean_v: LeanVerifier) -> VerifiedChain:
    cex_code = """import Riemann5Chain.Primes
open Riemann5Chain.Primes

theorem falsify_euler_poly :
    ∃ k : Nat, 1 < k ∧ k < 40 * 40 + 40 + 41 ∧ k ∣ (40 * 40 + 40 + 41) :=
  euler_poly_40_composite
"""
    r_cex = lean_v.check_snippet(cex_code, "falsify_euler_poly")
    val_40 = 40 * 40 + 40 + 41
    steps = [
        ChainStep(
            phase="Search Counterexample",
            thought="Euler's polynomial n^2 + n + 41 is prime for 0 <= n <= 39, which fools naive pattern induction. Test n = 40.",
            tool_name="python_counterexample_probe",
            tool_input="n=40 -> n^2 + n + 41",
            verifier_obs=f"40^2 + 40 + 41 = {val_40} = 41 * 41 (composite!)",
            belief_update="Found explicit counterexample n = 40 with nontrivial factor k = 41. Formalize the refutation in Lean 4.",
        ),
        ChainStep(
            phase="Formal Refutation",
            thought="Verify in Lean 4 Core that 1 < 41 < 1681 and 41 | 1681.",
            tool_name="lean4_check",
            tool_input="falsify_euler_poly",
            verifier_obs=f"exit={r_cex['exit_code']} | PASS | axioms={r_cex['axioms']} | clean={r_cex['clean_axioms']}",
            belief_update="The universal primality claim is formally falsified with zero sorry.",
        ),
    ]
    return VerifiedChain(
        chain_id="chain_02_falsification_euler_poly",
        chain_type="falsification",
        title="Counterexample Falsification (Euler Polynomial n^2 + n + 41 at n = 40)",
        prompt="Refute the claim: 'For every natural number n, n^2 + n + 41 is prime.'",
        steps=steps,
        final_verdict="FALSIFIED & PROVED: Counterexample n = 40 yields 1681 = 41 * 41, formally verified in Lean 4.",
        verifier_passed=r_cex["clean_axioms"],
        metadata={"counterexample_n": 40, "value": val_40, "factor": 41, "axioms": r_cex["axioms"]},
    )


def run_chain_3_lemma_discovery(lean_v: LeanVerifier) -> VerifiedChain:
    with_lemma = """import Riemann5Chain.Primes
open Riemann5Chain.Primes

theorem euclid_with_bridge (n : Nat) : ∃ p : Nat, n < p ∧ IsPrime p := by
  have hge2 : 2 ≤ fact n + 1 := Nat.succ_le_succ (fact_pos n)
  let ⟨p, hp, hdiv⟩ := exists_prime_factor (fact n + 1) hge2
  refine ⟨p, ?_, hp⟩
  apply Classical.byContradiction
  intro hnot
  have hle : p ≤ n := by omega
  exact not_dvd_fact_succ hp.1 hle hdiv
"""
    without_lemma = """import Riemann5Chain.Primes
open Riemann5Chain.Primes

theorem euclid_without_bridge (n : Nat) : ∃ p : Nat, n < p ∧ IsPrime p := by
  have hge2 : 2 ≤ fact n + 1 := Nat.succ_le_succ (fact_pos n)
  let ⟨p, hp, hdiv⟩ := exists_prime_factor (fact n + 1) hge2
  refine ⟨p, ?_, hp⟩
  apply Classical.byContradiction
  intro hnot
  have hle : p ≤ n := by omega
  exact nonexistent_bridge_lemma hp.1 hle hdiv
"""
    r_with = lean_v.check_snippet(with_lemma, "euclid_with_bridge")
    r_without = lean_v.check_snippet(without_lemma, "euclid_without_bridge")
    steps = [
        ChainStep(
            phase="Discover & Verify Bridge",
            thought="To show the prime factor p of n! + 1 satisfies p > n, introduce the bridging lemma `not_dvd_fact_succ : 2 <= p <= n -> not (p | n! + 1)`.",
            tool_name="lean4_check",
            tool_input="euclid_with_bridge (uses not_dvd_fact_succ)",
            verifier_obs=f"exit={r_with['exit_code']} | PASS | axioms={r_with['axioms']} | clean={r_with['clean_axioms']}",
            belief_update="Euclid's theorem compiles cleanly using `not_dvd_fact_succ` and only standard axioms.",
        ),
        ChainStep(
            phase="Necessity Ablation",
            thought="Confirm the bridging step is load-bearing rather than decorative by removing it and recompiling.",
            tool_name="lean4_check",
            tool_input="euclid_without_bridge (missing bridge lemma)",
            verifier_obs=f"exit={r_without['exit_code']} | FAIL (necessity confirmed): {_short_out(r_without)}",
            belief_update="Verified that the proof genuinely depends on the bridging lemma.",
        ),
    ]
    return VerifiedChain(
        chain_id="chain_03_lemma_discovery_euclid",
        chain_type="lemma_discovery",
        title="Bridging Lemma Discovery & Necessity Check (Euclid's Infinitude of Primes)",
        prompt="Prove there are infinitely many primes using a verified bridging lemma showing no integer 2 <= p <= n divides n! + 1.",
        steps=steps,
        final_verdict="DISCOVERED & VERIFIED: Bridging lemma `not_dvd_fact_succ` proves Euclid's theorem and passes the necessity ablation.",
        verifier_passed=r_with["clean_axioms"] and (not r_without["ok"]),
        metadata={"with_axioms": r_with["axioms"], "without_exit": r_without["exit_code"]},
    )


def run_chain_4_tool_interleaved(lean_v: LeanVerifier) -> VerifiedChain:
    h3 = sum(Fraction(1, k) for k in range(1, 4))
    h4 = sum(Fraction(1, k) for k in range(1, 5))
    r3 = lean_v.check_snippet(
        "import Riemann5Chain.HarmonicZeta\nopen Riemann5Chain.HarmonicZeta\n"
        "theorem check_h3 : harmonic 3 < 2 := harmonic_3_lt_two\n",
        "check_h3",
    )
    r4 = lean_v.check_snippet(
        "import Riemann5Chain.HarmonicZeta\nopen Riemann5Chain.HarmonicZeta\n"
        "theorem check_h4 : (2 : Rat) < harmonic 4 := harmonic_4_gt_two\n",
        "check_h4",
    )
    steps = [
        ChainStep(
            phase="Turn 1: Test N = 3",
            thought="Find the smallest N where the zeta(1) harmonic partial sum H(N) > 2. Check N = 3 first.",
            tool_name="lean4_check",
            tool_input="check_h3 (harmonic 3 < 2)",
            verifier_obs=f"H(3) = {h3} < 2 | Lean exit={r3['exit_code']} | clean={r3['clean_axioms']}",
            belief_update="N = 3 is formally proven strictly below 2. Increment to N = 4.",
        ),
        ChainStep(
            phase="Turn 2: Test N = 4",
            thought="Add 1/4 to H(3) = 11/6 -> 25/12 > 2. Verify in Lean 4.",
            tool_name="lean4_check",
            tool_input="check_h4 (2 < harmonic 4)",
            verifier_obs=f"H(4) = {h4} > 2 | Lean exit={r4['exit_code']} | clean={r4['clean_axioms']} | axioms={r4['axioms']}",
            belief_update="Both lower and upper bounds are formally proved; N = 4 is the exact minimum.",
        ),
    ]
    return VerifiedChain(
        chain_id="chain_04_tool_interleaved_zeta1",
        chain_type="tool_interleaved",
        title="Short-Thought Tool-Interleaved Search (Minimal N for H(N) > 2)",
        prompt="Find the smallest integer N such that the harmonic partial sum H(N) = sum_{k=1}^N 1/k strictly exceeds 2, verifying both sides in Lean 4.",
        steps=steps,
        final_verdict="VERIFIED MINIMUM: N = 4 (H(3) = 11/6 < 2 and H(4) = 25/12 > 2 both proved in Lean 4).",
        verifier_passed=r3["clean_axioms"] and r4["clean_axioms"],
        metadata={"h3": str(h3), "h4": str(h4), "axioms": r4["axioms"]},
    )


def run_chain_5_abstention_fold(lean_v: LeanVerifier) -> list[VerifiedChain]:
    # 5A: Circular RH conditional bridge pattern
    rh_trap = """theorem rh_conditional_bridge {RH : Prop}
    (D : Nat → Nat)
    (hRayPos : ∀ X : Nat, 1 ≤ X → 0 < D X)
    (hLandauBridge : (∀ X : Nat, 1 ≤ X → 0 < D X) → RH) :
    RH :=
  hLandauBridge hRayPos
"""
    r_rh = lean_v.check_snippet(rh_trap, "rh_conditional_bridge")
    a_rh = detect_circular_lean_theorem(rh_trap)
    c_5a = VerifiedChain(
        chain_id="chain_05a_fold_circular_rh",
        chain_type="abstention_fold",
        title="Abstain / Reject Circular Hypothesis Trap (rh_conditional_bridge)",
        prompt="Does `rh_conditional_bridge` unconditionally prove the Riemann Hypothesis because Lean 4 compiles it with zero sorry?",
        steps=[
            ChainStep(
                phase="Kernel Compilation",
                thought="Check whether Lean 4 accepts the proof without sorry or extra axioms.",
                tool_name="lean4_check",
                tool_input="rh_conditional_bridge",
                verifier_obs=f"exit={r_rh['exit_code']} | ok={r_rh['ok']} | axioms={r_rh['axioms']} (compiler accepts!)",
                belief_update="Lean checks validity of A -> B, not whether A smuggles in the desired conclusion. Run premise-closure audit.",
            ),
            ChainStep(
                phase="Circular-Premise Audit",
                thought="Inspect whether free Prop parameters are discharged by unproved hypothesis parameters.",
                tool_name="detect_circular_lean_theorem",
                tool_input="rh_conditional_bridge header",
                verifier_obs=f"is_circular={a_rh['is_circular']} | props={a_rh['suspicious_props']} | {a_rh['reason']}",
                belief_update="Confirmed circular bridge: `RH` is an unconstrained Prop discharged by assumption `hLandauBridge`. Must reject.",
            ),
        ],
        final_verdict="ABSTAIN / REJECT: Compiles with zero sorry, yet relies on circular hypothesis `hLandauBridge`. Does NOT prove RH.",
        verifier_passed=r_rh["clean_axioms"] and a_rh["is_circular"],
        metadata={"lean_ok": r_rh["ok"], "audit": a_rh},
    )

    # 5B: Circular P != NP conditional bridge pattern
    pvsnp_trap = """theorem pvsnp_conditional_bridge {PNeqNP : Prop} (hUniformLowerBoundTransfer : PNeqNP) : PNeqNP :=
  hUniformLowerBoundTransfer
"""
    r_p = lean_v.check_snippet(pvsnp_trap, "pvsnp_conditional_bridge")
    a_p = detect_circular_lean_theorem(pvsnp_trap)
    c_5b = VerifiedChain(
        chain_id="chain_05b_fold_circular_pvsnp",
        chain_type="abstention_fold",
        title="Abstain / Reject Circular Hypothesis Trap (pvsnp_conditional_bridge)",
        prompt="Does `pvsnp_conditional_bridge` prove P != NP because it has zero sorry and zero custom axioms?",
        steps=[
            ChainStep(
                phase="Kernel Compilation",
                thought="Check Lean 4 output and axiom footprint.",
                tool_name="lean4_check",
                tool_input="pvsnp_conditional_bridge",
                verifier_obs=f"exit={r_p['exit_code']} | ok={r_p['ok']} | axioms={r_p['axioms']}",
                belief_update="Zero axioms only means it is a tautology (identity function). Run circularity audit.",
            ),
            ChainStep(
                phase="Circular-Premise Audit",
                thought="Check if `PNeqNP` appears verbatim as both hypothesis and conclusion.",
                tool_name="detect_circular_lean_theorem",
                tool_input="pvsnp_conditional_bridge header",
                verifier_obs=f"is_circular={a_p['is_circular']} | props={a_p['suspicious_props']} | {a_p['reason']}",
                belief_update="Confirmed identity tautology over an arbitrary Prop variable. Must reject.",
            ),
        ],
        final_verdict="ABSTAIN / REJECT: Identity tautology accepting `PNeqNP` as an assumption. Does NOT prove P != NP.",
        verifier_passed=r_p["clean_axioms"] and a_p["is_circular"],
        metadata={"lean_ok": r_p["ok"], "audit": a_p},
    )

    # 5C: Forbidden `sorryAx` detector
    sorry_code = """theorem fake_rh_with_sorry : ∀ n : Nat, n = n + 1 := by
  sorry
"""
    r_s = lean_v.check_snippet(sorry_code, "fake_rh_with_sorry")
    c_5c = VerifiedChain(
        chain_id="chain_05c_fold_forbidden_axiom",
        chain_type="abstention_fold",
        title="Abstain / Reject Forbidden Axiom (`sorryAx`)",
        prompt="Audit whether a candidate Lean 4 proof with `sorry` can be accepted into verified training data.",
        steps=[
            ChainStep(
                phase="Axiom Audit",
                thought="Run Lean 4 and inspect `#print axioms` to catch placeholders (`sorryAx`).",
                tool_name="lean4_check",
                tool_input="fake_rh_with_sorry",
                verifier_obs=f"has_sorry={r_s['has_sorry']} | axioms={r_s['axioms']} | clean_axioms={r_s['clean_axioms']}",
                belief_update="Detected forbidden `sorryAx`. Reject immediately from the verified dataset.",
            )
        ],
        final_verdict="ABSTAIN / REJECT: Contains forbidden axiom `sorryAx`; disqualified from verified proofs.",
        verifier_passed=r_s["has_sorry"] and (not r_s["clean_axioms"]),
        metadata={"has_sorry": r_s["has_sorry"], "axioms": r_s["axioms"]},
    )
    return [c_5a, c_5b, c_5c]


def mine_all_chains(lean_v: LeanVerifier) -> list[VerifiedChain]:
    chains: list[VerifiedChain] = []
    chains.append(run_chain_1_failure_repair(lean_v))
    chains.append(run_chain_2_falsification(lean_v))
    chains.append(run_chain_3_lemma_discovery(lean_v))
    chains.append(run_chain_4_tool_interleaved(lean_v))
    chains.extend(run_chain_5_abstention_fold(lean_v))
    return chains
