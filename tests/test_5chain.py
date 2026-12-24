"""Unit tests for riemann-5chain-lean4."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from riemann_5chain import LeanVerifier, detect_circular_lean_theorem, mine_all_chains, to_sft_record


def test_circular_detector_catches_traps_and_clears_real_theorems() -> None:
    rh_trap = """
    theorem rh_conditional_bridge {RH : Prop}
        (D : Nat → Nat)
        (hLandauBridge : (∀ X, 0 < D X) → RH) :
        RH := by
      sorry
    """
    pvsnp_trap = """
    theorem pvsnp_conditional_bridge {PNeqNP : Prop} (hUniformLowerBoundTransfer : PNeqNP) :
        (1 = 1) ∧ PNeqNP := ⟨rfl, hUniformLowerBoundTransfer⟩
    """
    real_euclid = """
    theorem infinitude_of_primes (n : Nat) : ∃ p : Nat, n < p ∧ IsPrime p := by
      sorry
    """
    r_rh = detect_circular_lean_theorem(rh_trap)
    assert r_rh["is_circular"] is True and "RH" in r_rh["suspicious_props"]

    r_p = detect_circular_lean_theorem(pvsnp_trap)
    assert r_p["is_circular"] is True and "PNeqNP" in r_p["suspicious_props"]

    r_e = detect_circular_lean_theorem(real_euclid)
    assert r_e["is_circular"] is False


def test_live_all_7_chains_and_sft_schema() -> None:
    lean_v = LeanVerifier(REPO / "lean4")
    if not lean_v.is_available():
        pytest.skip("Lean 4 toolchain unavailable in environment")
    chains = mine_all_chains(lean_v)
    assert len(chains) == 7
    assert all(c.verifier_passed for c in chains)
    for c in chains:
        rec = to_sft_record(c)
        assert rec["verified"] is True
        assert [m["role"] for m in rec["messages"]] == ["system", "user", "assistant"]
        body = rec["messages"][2]["content"]
        for tag in ("<think>", "</think>", "<tool_call", "</tool_call>", "<verifier_obs>", "</verifier_obs>", "<belief>", "</belief>", "<final>", "</final>"):
            assert tag in body
