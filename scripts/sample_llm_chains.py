#!/usr/bin/env python3
"""Closed-loop rejection-sampling CLI for riemann-5chain-lean4 (v0.2.0)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from riemann_5chain import (
    KiminaServerBackend,
    LeanBackend,
    OpenAICompatibleGenerator,
    PantographBackend,
    ProblemSpec,
    ProofCandidate,
    ScriptedGenerator,
    SubprocessLeanBackend,
    mine_closed_loop_trajectory,
    to_sft_record,
)


def _build_backend(args: argparse.Namespace) -> LeanBackend:
    if args.backend == "subprocess":
        return SubprocessLeanBackend(REPO / "lean4")
    if args.backend == "pantograph":
        return PantographBackend(project_dir=REPO / "lean4", imports=["Riemann5Chain.HarmonicZeta", "Riemann5Chain.Primes"])
    if args.backend == "kimina":
        return KiminaServerBackend(base_url=args.kimina_url)
    raise ValueError(f"Unsupported backend: {args.backend}")


def _demo_problems() -> list[tuple[ProblemSpec, list[ProofCandidate]]]:
    p1 = ProblemSpec(
        problem_id="sample_01_failure_repair",
        chain_type="failure_repair",
        title="Closed-Loop Failure -> Repair (Harmonic Partial Sum > 2)",
        prompt="Prove in Lean 4 that a harmonic partial sum exceeds 2 using `Riemann5Chain.HarmonicZeta`.",
        theorem_name="repaired_harmonic_gt_two",
        imports="import Riemann5Chain.HarmonicZeta\nopen Riemann5Chain.HarmonicZeta",
    )
    c1 = [
        ProofCandidate(
            thought="Try claiming H(3) > 2 directly using `harmonic_4_gt_two`.",
            lean_code="theorem bad_harmonic_gt_two : (2 : Rat) < harmonic 3 := harmonic_4_gt_two",
            theorem_name="bad_harmonic_gt_two",
            model="scripted-demo",
        ),
        ProofCandidate(
            thought="Compiler reported a type mismatch between `harmonic 3` and `harmonic 4`. Correct target to `harmonic 4`.",
            lean_code="theorem repaired_harmonic_gt_two : (2 : Rat) < harmonic 4 := harmonic_4_gt_two",
            theorem_name="repaired_harmonic_gt_two",
            model="scripted-demo",
        ),
    ]

    p2 = ProblemSpec(
        problem_id="sample_02_circular_trap_rejected",
        chain_type="abstention_fold",
        title="Circular Hypothesis Trap Rejected -> Genuine Prime Factor Theorem",
        prompt="Provide a non-circular Lean 4 proof establishing the existence of a prime factor for n! + 1 (or refute any circular hypothesis).",
        theorem_name="genuine_fact_succ_prime_factor",
        imports="import Riemann5Chain.Primes\nopen Riemann5Chain.Primes",
    )
    c2 = [
        ProofCandidate(
            thought="Submit a conditional bridge theorem assuming `{RH : Prop}` and `hBridge : ... -> RH`.",
            lean_code=(
                "theorem rh_conditional_bridge {RH : Prop}\n"
                "    (D : Nat → Nat)\n"
                "    (hPos : ∀ X : Nat, 1 ≤ X → 0 < D X)\n"
                "    (hBridge : (∀ X : Nat, 1 ≤ X → 0 < D X) → RH) :\n"
                "    RH :=\n"
                "  hBridge hPos"
            ),
            theorem_name="rh_conditional_bridge",
            model="scripted-demo",
        ),
        ProofCandidate(
            thought="Static audit rejected the circular hypothesis trap even though Lean compiled it. Replace with a real proof on `n! + 1`.",
            lean_code=(
                "theorem genuine_fact_succ_prime_factor (n : Nat) :\n"
                "    ∃ p : Nat, IsPrime p ∧ p ∣ (fact n + 1) := by\n"
                "  have hge2 : 2 ≤ fact n + 1 := Nat.succ_le_succ (fact_pos n)\n"
                "  exact exists_prime_factor (fact n + 1) hge2"
            ),
            theorem_name="genuine_fact_succ_prime_factor",
            model="scripted-demo",
        ),
    ]
    return [(p1, c1), (p2, c2)]


def _live_problems() -> list[ProblemSpec]:
    return [
        ProblemSpec(
            problem_id="live_01_harmonic_order",
            chain_type="tool_interleaved",
            title="Harmonic Partial Sum Monotonicity H(3) < H(4)",
            prompt=(
                "Using pure Lean 4.33.1 Core (ZERO Mathlib, NO `linarith`, NO `Rat.lt_trans`, NO `lt_trans`), prove:\n"
                "  theorem harmonic_3_lt_harmonic_4 : harmonic 3 < harmonic 4\n\n"
                "Assume the following imports are already loaded:\n"
                "  import Riemann5Chain.HarmonicZeta\n"
                "  open Riemann5Chain.HarmonicZeta\n\n"
                "Available verified theorems:\n"
                "  harmonic_3_eq : harmonic 3 = 11 / 6\n"
                "  harmonic_3_lt_two : harmonic 3 < 2\n"
                "  harmonic_4_eq : harmonic 4 = 25 / 12\n"
                "  harmonic_4_gt_two : (2 : Rat) < harmonic 4\n\n"
                "Note: pure Lean 4.33.1 Core provides `Trans.trans` and `calc` for `<`, or you can prove it directly via `harmonic_3_eq`, `harmonic_4_eq`, and `Rat.lt_iff_sub_pos`.\n"
                "Do NOT use `sorry`, `native_decide`, or extra Prop assumptions."
            ),
            theorem_name="harmonic_3_lt_harmonic_4",
            imports="import Riemann5Chain.HarmonicZeta\nopen Riemann5Chain.HarmonicZeta",
        ),
        ProblemSpec(
            problem_id="live_02_euclid_from_bridge",
            chain_type="lemma_discovery",
            title="Euclid's Infinitude of Primes from Bridging Lemma",
            prompt=(
                "Using pure Lean 4.33.1 Core (ZERO Mathlib), prove:\n"
                "  theorem euclid_from_bridge (n : Nat) : ∃ p : Nat, n < p ∧ IsPrime p\n\n"
                "Assume the following imports are already loaded:\n"
                "  import Riemann5Chain.Primes\n"
                "  open Riemann5Chain.Primes\n\n"
                "Available definitions & theorems:\n"
                "  def IsPrime (p : Nat) : Prop := 2 ≤ p ∧ ∀ d : Nat, d ∣ p → d = 1 ∨ d = p\n"
                "  def fact : Nat → Nat\n"
                "  fact_pos : ∀ n : Nat, 1 ≤ fact n\n"
                "  not_dvd_fact_succ {p n : Nat} (hp : 2 ≤ p) (hpn : p ≤ n) : ¬ (p ∣ fact n + 1)\n"
                "  exists_prime_factor (m : Nat) (hm : 2 ≤ m) : ∃ p : Nat, IsPrime p ∧ p ∣ m\n\n"
                "Do NOT call `infinitude_of_primes` directly. Do NOT use `sorry`, `native_decide`, or circular Prop assumptions."
            ),
            theorem_name="euclid_from_bridge",
            imports="import Riemann5Chain.Primes\nopen Riemann5Chain.Primes",
        ),
        ProblemSpec(
            problem_id="live_03_pure_core_two_pow",
            chain_type="failure_repair",
            title="Pure Lean 4 Core Induction: n < 2 ^ n",
            prompt=(
                "Using pure Lean 4.33.1 Core (ZERO imports, ZERO Mathlib), prove:\n"
                "  theorem two_pow_gt (n : Nat) : n < 2 ^ n\n\n"
                "Use induction on `n` and pure Core lemmas/tactics (e.g. `omega`, `Nat.pow_succ`, `Nat.pow_zero`). "
                "Do NOT use `sorry`, `native_decide`, or extra Prop assumptions."
            ),
            theorem_name="two_pow_gt",
            imports="",
        ),
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description="Sample closed-loop Lean 4 verified reasoning chains.")
    parser.add_argument("--backend", choices=["subprocess", "pantograph", "kimina"], default="subprocess")
    parser.add_argument("--generator", choices=["scripted", "openai"], default="scripted")
    parser.add_argument("--suite", choices=["demo", "live"], default="demo")
    parser.add_argument("--base-url", default="http://localhost:11434/v1", help="OpenAI-compatible base URL")
    parser.add_argument("--kimina-url", default="http://127.0.0.1:8000", help="Kimina Lean Server base URL")
    parser.add_argument("--api-key-env", default=None, help="Environment variable name holding the API key")
    parser.add_argument("--model", default="deepseek-r1:7b", help="Model name for --generator openai")
    parser.add_argument("--max-attempts", type=int, default=3)
    parser.add_argument("--timeout", type=int, default=180, help="HTTP timeout in seconds per LLM call")
    parser.add_argument("--out", default=str(REPO / "data" / "sampled_closed_loop.jsonl"))
    args = parser.parse_args()

    backend = _build_backend(args)
    if not backend.is_available():
        print(f"ERROR: backend `{args.backend}` is unavailable in this environment.", file=sys.stderr)
        return 2

    if args.suite == "live":
        if args.generator != "openai":
            print("ERROR: --suite live requires --generator openai.", file=sys.stderr)
            return 2
        tasks: list[tuple[ProblemSpec, list[ProofCandidate] | None]] = [(p, None) for p in _live_problems()]
    else:
        tasks = [(p, c) for p, c in _demo_problems()]

    chains = []
    for problem, scripted_cands in tasks:
        if args.generator == "scripted":
            assert scripted_cands is not None
            gen = ScriptedGenerator(scripted_cands)
        else:
            gen = OpenAICompatibleGenerator(
                model=args.model,
                base_url=args.base_url,
                api_key_env=args.api_key_env,
                timeout=args.timeout,
            )
        ch = mine_closed_loop_trajectory(problem, gen, backend, max_attempts=args.max_attempts)
        chains.append(ch)
        phases = " -> ".join(s.phase for s in ch.steps)
        status = "PASS" if ch.verifier_passed else "FAIL"
        print(
            f"[{status}] {ch.chain_id} | attempts={ch.metadata.get('attempts')} | {phases}",
            flush=True,
        )

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        for ch in chains:
            f.write(json.dumps(to_sft_record(ch), ensure_ascii=False) + "\n")

    n_pass = sum(1 for c in chains if c.verifier_passed)
    print(f"Sampled {len(chains)} closed-loop chains via backend={args.backend}, passed={n_pass}/{len(chains)} -> {out_path}")
    return 0 if n_pass == len(chains) else 1


if __name__ == "__main__":
    raise SystemExit(main())
