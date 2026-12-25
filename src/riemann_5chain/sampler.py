"""Closed-loop rejection-sampling miner driven by a LeanBackend & CandidateGenerator."""

from __future__ import annotations

from dataclasses import dataclass

from .backends import LeanBackend
from .engine import ChainStep, VerifiedChain, _short_out
from .generators import CandidateGenerator
from .verifiers import detect_circular_lean_theorem


@dataclass
class ProblemSpec:
    """Specification of a Lean 4 proving task for closed-loop sampling."""

    problem_id: str
    chain_type: str
    title: str
    prompt: str
    theorem_name: str
    imports: str = ""
    require_no_circular: bool = True


def _assemble_code(imports: str, lean_code: str) -> str:
    imp = imports.strip()
    body = lean_code.strip()
    if not imp:
        return body + "\n"
    first_imp = imp.splitlines()[0].strip()
    if first_imp and first_imp in body:
        return body + "\n"
    return f"{imp}\n\n{body}\n"


def mine_closed_loop_trajectory(
    problem: ProblemSpec,
    generator: CandidateGenerator,
    backend: LeanBackend,
    max_attempts: int = 3,
) -> VerifiedChain:
    """Sample proof candidates iteratively until one passes kernel & audit gates."""
    steps: list[ChainStep] = []
    failure_history: list[str] = []
    feedback: str | None = None
    last_model = ""
    last_axioms: list[str] = []

    for attempt in range(1, max_attempts + 1):
        cand = generator.generate(problem.prompt, feedback=feedback, attempt=attempt)
        last_model = cand.model
        code = _assemble_code(problem.imports, cand.lean_code)
        target_name = cand.theorem_name or problem.theorem_name

        res = backend.check_snippet(code, theorem_name=target_name)
        circ = detect_circular_lean_theorem(code)
        last_axioms = list(res.get("axioms") or [])

        is_circular_violation = problem.require_no_circular and bool(circ["is_circular"])
        has_forbidden_axiom = bool(res.get("has_sorry")) or bool(res.get("has_trust_compiler"))
        accepted = bool(res.get("ok")) and bool(res.get("clean_axioms")) and (not is_circular_violation)

        thought = cand.thought or f"Submit candidate theorem `{target_name}` (attempt {attempt})."
        tool_name = f"lean4_check:{backend.backend_name}"

        if accepted:
            steps.append(
                ChainStep(
                    phase=f"Attempt {attempt} (Verified)",
                    thought=thought,
                    tool_name=tool_name,
                    tool_input=target_name,
                    verifier_obs=(
                        f"exit={res.get('exit_code')} | PASS | axioms={res.get('axioms')} "
                        f"| clean={res.get('clean_axioms')} | circular=False"
                    ),
                    belief_update="Candidate passed Lean kernel compilation, axiom allowlist, and circularity audit.",
                )
            )
            return VerifiedChain(
                chain_id=problem.problem_id,
                chain_type=problem.chain_type,
                title=problem.title,
                prompt=problem.prompt,
                steps=steps,
                final_verdict=(
                    f"VERIFIED on attempt {attempt}/{max_attempts} via `{backend.backend_name}` "
                    f"with axioms={res.get('axioms')}."
                ),
                verifier_passed=True,
                metadata={
                    "attempts": attempt,
                    "max_attempts": max_attempts,
                    "backend": backend.backend_name,
                    "model": last_model,
                    "axioms": last_axioms,
                },
            )

        if is_circular_violation and res.get("ok"):
            obs = (
                f"exit={res.get('exit_code')} | Lean compiled, YET REJECTED (Circular Trap) | "
                f"props={circ['suspicious_props']} | {circ['reason']}"
            )
            belief = "Do not smuggle the conclusion as a hypothesis. Provide a genuine non-circular proof."
            reason = f"REJECTED by circular-premise audit: {circ['reason']}"
            phase = f"Attempt {attempt} (Rejected: Circular Trap)"
        elif res.get("ok") and (has_forbidden_axiom or not res.get("clean_axioms")):
            obs = (
                f"exit={res.get('exit_code')} | REJECTED (Forbidden Axiom) | "
                f"axioms={res.get('axioms')} | has_sorry={res.get('has_sorry')} "
                f"| has_trust_compiler={res.get('has_trust_compiler')}"
            )
            belief = "Remove `sorry`, `native_decide`, or non-standard axioms and retry."
            reason = (
                f"REJECTED by axiom audit: axioms={res.get('axioms')}, "
                f"has_sorry={res.get('has_sorry')}, has_trust_compiler={res.get('has_trust_compiler')}."
            )
            phase = f"Attempt {attempt} (Rejected: Forbidden Axiom)"
        else:
            err_excerpt = _short_out(res)
            obs = f"exit={res.get('exit_code')} | REJECTED (Compiler Error): {err_excerpt}"
            belief = "Read the Lean 4 compiler error carefully, fix the tactic or type mismatch, and retry."
            reason = f"Lean 4 compiler error (exit={res.get('exit_code')}): {err_excerpt}"
            phase = f"Attempt {attempt} (Compiler Fail)"

        code_summary = " ".join(cand.lean_code.strip().split())[:240]
        failure_history.append(f"Attempt {attempt} [{phase}]: code=`{code_summary}` -> {reason}")
        feedback = (
            "\n".join(failure_history)
            + "\nDo NOT repeat any previously failed identifier, tactic, or approach. Use a different valid Lean 4.33.1 Core proof."
        )

        steps.append(
            ChainStep(
                phase=phase,
                thought=thought,
                tool_name=tool_name,
                tool_input=target_name,
                verifier_obs=obs,
                belief_update=belief,
            )
        )

    return VerifiedChain(
        chain_id=problem.problem_id,
        chain_type=problem.chain_type,
        title=problem.title,
        prompt=problem.prompt,
        steps=steps,
        final_verdict=f"ABSTAIN / UNVERIFIED after {max_attempts} attempts.",
        verifier_passed=False,
        metadata={
            "attempts": max_attempts,
            "max_attempts": max_attempts,
            "backend": backend.backend_name,
            "model": last_model,
            "axioms": last_axioms,
        },
    )


def mine_batch(
    problems: list[ProblemSpec],
    generator: CandidateGenerator,
    backend: LeanBackend,
    max_attempts: int = 3,
) -> list[VerifiedChain]:
    """Run closed-loop sampling over a batch of ProblemSpec items."""
    return [
        mine_closed_loop_trajectory(p, generator, backend, max_attempts=max_attempts)
        for p in problems
    ]
