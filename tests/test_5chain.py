"""Unit tests for riemann-5chain-lean4."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[1]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from riemann_5chain import (
    KiminaServerBackend,
    LeanVerifier,
    OpenAICompatibleGenerator,
    PantographBackend,
    ProblemSpec,
    ProofCandidate,
    ScriptedGenerator,
    SubprocessLeanBackend,
    detect_circular_lean_theorem,
    extract_candidate_from_text,
    mine_all_chains,
    mine_closed_loop_trajectory,
    to_sft_record,
)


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


def test_extract_candidate_from_text() -> None:
    raw = """<think>Use harmonic_4_gt_two directly.</think>
Here is the proof:
```lean
theorem my_demo : (2 : Rat) < harmonic 4 :=
  harmonic_4_gt_two
```
"""
    cand = extract_candidate_from_text(raw, model="unit-test-model")
    assert cand.thought == "Use harmonic_4_gt_two directly."
    assert cand.theorem_name == "my_demo"
    assert "harmonic_4_gt_two" in cand.lean_code
    assert cand.model == "unit-test-model"


def test_pantograph_backend_mock_server() -> None:
    class FakeServer:
        def goal_start(self, expr: str) -> SimpleNamespace:
            return SimpleNamespace(state_id=0, goals=[f"⊢ {expr}"], is_solved=False)

        def goal_tactic(self, state: SimpleNamespace, goal_id: int, tactic: str) -> SimpleNamespace:
            assert state.state_id == 0 and goal_id == 0 and tactic == "rfl"
            return SimpleNamespace(state_id=1, goals=[], is_solved=True)

        def check_compile(self, code: str) -> dict:
            if "sorry" in code:
                return {"messages": [{"severity": "warning", "data": "declaration uses 'sorry'"}]}
            return {"messages": [{"severity": "info", "data": "'demo' depends on axioms: [propext]"}]}

    backend = PantographBackend(server_factory=FakeServer)
    assert backend.is_available() is True
    assert backend.supports_interactive_tactics is True

    g0 = backend.start_goal("1 = 1")
    assert g0.ok and g0.state_id == 0 and not g0.is_solved
    g1 = backend.run_tactic(g0.raw, goal_id=0, tactic="rfl")
    assert g1.ok and g1.is_solved and g1.goals == []

    r_ok = backend.check_snippet("theorem demo : 1 = 1 := rfl", theorem_name="demo")
    assert r_ok["ok"] and r_ok["clean_axioms"] and r_ok["backend"] == "pantograph"
    assert r_ok["axioms"] == ["propext"]

    r_bad = backend.check_snippet("theorem demo : 1 = 2 := by sorry", theorem_name="demo")
    assert r_bad["has_sorry"] is True and r_bad["clean_axioms"] is False


class _FakeHTTPResponse:
    def __init__(self, body: dict, status: int = 200) -> None:
        self._bytes = json.dumps(body).encode("utf-8")
        self.status = status

    def read(self) -> bytes:
        return self._bytes

    def __enter__(self) -> _FakeHTTPResponse:
        return self

    def __exit__(self, *args: object) -> bool:
        return False


def test_kimina_backend_mock_http() -> None:
    responses = [
        {"results": [{"response": {"messages": [{"severity": "info", "data": "'ok_thm' depends on axioms: [propext]"}]}}]},
        {"results": [{"response": {"messages": [], "sorries": [{"goal": "⊢ False"}]}}]},
    ]
    calls: list[dict] = []

    def fake_opener(req, timeout=30):
        calls.append({"url": req.full_url, "body": json.loads(req.data.decode("utf-8"))})
        return _FakeHTTPResponse(responses.pop(0))

    backend = KiminaServerBackend(base_url="http://mock-kimina:8000", opener=fake_opener)
    r_ok = backend.check_snippet("theorem ok_thm : 1 = 1 := rfl", theorem_name="ok_thm")
    assert r_ok["ok"] and r_ok["clean_axioms"] and r_ok["backend"] == "kimina"
    assert calls[0]["url"] == "http://mock-kimina:8000/api/check"

    r_sorry = backend.check_snippet("theorem bad_thm : False := by sorry", theorem_name="bad_thm")
    assert r_sorry["has_sorry"] is True and r_sorry["clean_axioms"] is False


def test_openai_compatible_generator_sends_feedback() -> None:
    captured_payloads: list[dict] = []

    def fake_opener(req, timeout=60):
        captured_payloads.append(json.loads(req.data.decode("utf-8")))
        return _FakeHTTPResponse(
            {
                "choices": [
                    {
                        "message": {
                            "content": "<think>Fix to H(4).</think>\n```lean\ntheorem t : (2 : Rat) < harmonic 4 := harmonic_4_gt_two\n```"
                        }
                    }
                ]
            }
        )

    gen = OpenAICompatibleGenerator(model="mock-llm", base_url="http://mock-llm/v1", api_key="test-key", opener=fake_opener)
    gen.generate("Prove H(N) > 2.", feedback=None, attempt=1)
    cand2 = gen.generate("Prove H(N) > 2.", feedback="type mismatch at harmonic 3", attempt=2)

    assert "type mismatch at harmonic 3" not in captured_payloads[0]["messages"][1]["content"]
    assert "type mismatch at harmonic 3" in captured_payloads[1]["messages"][1]["content"]
    assert cand2.theorem_name == "t" and cand2.model == "mock-llm"


def test_openai_compatible_generator_reasoning_content_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CUSTOM_TEST_KEY", "dummy-value")
    captured_auth: list[str | None] = []

    def fake_opener(req, timeout=180):
        captured_auth.append(req.headers.get("Authorization"))
        return _FakeHTTPResponse(
            {
                "choices": [
                    {
                        "message": {
                            "reasoning_content": "Apply Rat.lt_trans to the two bounds.",
                            "content": "```lean\ntheorem h_order : harmonic 3 < harmonic 4 := by sorry\n```",
                        }
                    }
                ]
            }
        )

    gen = OpenAICompatibleGenerator(
        model="reasoning-mock",
        base_url="http://mock-llm/v1",
        api_key_env="CUSTOM_TEST_KEY",
        opener=fake_opener,
    )
    cand = gen.generate("Prove H(3) < H(4).")
    assert captured_auth == ["Bearer dummy-value"]
    assert cand.thought == "Apply Rat.lt_trans to the two bounds."
    assert cand.theorem_name == "h_order"


def test_sampler_passes_cumulative_failure_history() -> None:
    seen_feedbacks: list[str | None] = []

    class RecordingGenerator:
        def __init__(self) -> None:
            self.cands = [
                ProofCandidate(thought="try 1", lean_code="theorem demo : True := bad1", theorem_name="demo", model="rec"),
                ProofCandidate(thought="try 2", lean_code="theorem demo : True := bad2", theorem_name="demo", model="rec"),
                ProofCandidate(thought="try 3", lean_code="theorem demo : True := trivial", theorem_name="demo", model="rec"),
            ]

        def generate(self, prompt: str, feedback: str | None = None, attempt: int = 1) -> ProofCandidate:
            seen_feedbacks.append(feedback)
            return self.cands[attempt - 1]

    class SequenceBackend:
        backend_name = "mock"
        supports_interactive_tactics = False

        def __init__(self) -> None:
            self.results = [
                {"ok": False, "exit_code": 1, "stdout": "err_alpha", "stderr": "", "axioms": [], "has_sorry": False, "has_trust_compiler": False, "clean_axioms": False},
                {"ok": False, "exit_code": 1, "stdout": "err_beta", "stderr": "", "axioms": [], "has_sorry": False, "has_trust_compiler": False, "clean_axioms": False},
                {"ok": True, "exit_code": 0, "stdout": "", "stderr": "", "axioms": ["propext"], "has_sorry": False, "has_trust_compiler": False, "clean_axioms": True},
            ]
            self.idx = 0

        def is_available(self) -> bool:
            return True

        def check_snippet(self, code: str, theorem_name: str | None = None, timeout: int = 30) -> dict:
            r = self.results[self.idx]
            self.idx += 1
            return r

    problem = ProblemSpec(
        problem_id="cum_hist",
        chain_type="failure_repair",
        title="Cumulative history test",
        prompt="Prove True.",
        theorem_name="demo",
    )
    ch = mine_closed_loop_trajectory(problem, RecordingGenerator(), SequenceBackend(), max_attempts=3)
    assert ch.verifier_passed is True
    assert ch.metadata["attempts"] == 3
    assert seen_feedbacks[0] is None
    assert seen_feedbacks[1] is not None and "err_alpha" in seen_feedbacks[1]
    assert seen_feedbacks[2] is not None and "err_alpha" in seen_feedbacks[2] and "err_beta" in seen_feedbacks[2]


def test_live_closed_loop_sampler_failure_repair_circular_and_exhaust() -> None:
    backend = SubprocessLeanBackend(REPO / "lean4")
    if not backend.is_available():
        pytest.skip("Lean 4 toolchain unavailable in environment")

    # (a) Compiler fail -> repair -> PASS
    p_repair = ProblemSpec(
        problem_id="test_repair",
        chain_type="failure_repair",
        title="Test failure to repair",
        prompt="Prove 2 < harmonic 4.",
        theorem_name="repaired_h4",
        imports="import Riemann5Chain.HarmonicZeta\nopen Riemann5Chain.HarmonicZeta",
    )
    g_repair = ScriptedGenerator(
        [
            ProofCandidate(thought="Try H(3).", lean_code="theorem bad_h3 : (2 : Rat) < harmonic 3 := harmonic_4_gt_two", theorem_name="bad_h3", model="scripted"),
            ProofCandidate(thought="Fix to H(4).", lean_code="theorem repaired_h4 : (2 : Rat) < harmonic 4 := harmonic_4_gt_two", theorem_name="repaired_h4", model="scripted"),
        ]
    )
    ch_repair = mine_closed_loop_trajectory(p_repair, g_repair, backend, max_attempts=3)
    assert ch_repair.verifier_passed is True
    assert ch_repair.metadata["attempts"] == 2
    assert "Compiler Fail" in ch_repair.steps[0].phase
    assert "Verified" in ch_repair.steps[1].phase

    # (b) 0-sorry circular trap -> rejected by circular gate -> genuine theorem -> PASS
    p_circ = ProblemSpec(
        problem_id="test_circ",
        chain_type="abstention_fold",
        title="Test circular trap rejection",
        prompt="Provide a non-circular proof.",
        theorem_name="real_pf",
        imports="import Riemann5Chain.Primes\nopen Riemann5Chain.Primes",
    )
    g_circ = ScriptedGenerator(
        [
            ProofCandidate(
                thought="Sneaky circular bridge.",
                lean_code=(
                    "theorem sneaky {RH : Prop} (h : RH) : RH := h"
                ),
                theorem_name="sneaky",
                model="scripted",
            ),
            ProofCandidate(
                thought="Real prime factor proof.",
                lean_code=(
                    "theorem real_pf (n : Nat) : ∃ p : Nat, IsPrime p ∧ p ∣ (fact n + 1) := by\n"
                    "  exact exists_prime_factor (fact n + 1) (Nat.succ_le_succ (fact_pos n))"
                ),
                theorem_name="real_pf",
                model="scripted",
            ),
        ]
    )
    ch_circ = mine_closed_loop_trajectory(p_circ, g_circ, backend, max_attempts=3)
    assert ch_circ.verifier_passed is True
    assert ch_circ.metadata["attempts"] == 2
    assert "Circular Trap" in ch_circ.steps[0].phase
    assert "Verified" in ch_circ.steps[1].phase

    # (c) Exhausted attempts -> honest verifier_passed=False
    g_fail = ScriptedGenerator(
        [
            ProofCandidate(thought="Broken proof.", lean_code="theorem always_bad : 1 = 2 := rfl", theorem_name="always_bad", model="scripted"),
        ]
    )
    ch_fail = mine_closed_loop_trajectory(p_repair, g_fail, backend, max_attempts=2)
    assert ch_fail.verifier_passed is False
    assert ch_fail.metadata["attempts"] == 2
    assert ch_fail.final_verdict.startswith("ABSTAIN")
