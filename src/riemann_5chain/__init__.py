"""Closed-loop 5-chain verified reasoning engine for elementary number theory in Lean 4."""

from .backends import (
    GoalStepResult,
    KiminaServerBackend,
    LeanBackend,
    PantographBackend,
    SubprocessLeanBackend,
)
from .engine import (
    ChainStep,
    VerifiedChain,
    mine_all_chains,
    to_sft_record,
)
from .generators import (
    CandidateGenerator,
    OpenAICompatibleGenerator,
    ProofCandidate,
    ScriptedGenerator,
    extract_candidate_from_text,
)
from .sampler import (
    ProblemSpec,
    mine_batch,
    mine_closed_loop_trajectory,
)
from .verifiers import (
    FORBIDDEN_AXIOMS,
    STANDARD_AXIOMS,
    LeanVerifier,
    detect_circular_lean_theorem,
    parse_axioms_and_audit,
)

__all__ = [
    "FORBIDDEN_AXIOMS",
    "STANDARD_AXIOMS",
    "CandidateGenerator",
    "ChainStep",
    "GoalStepResult",
    "KiminaServerBackend",
    "LeanBackend",
    "LeanVerifier",
    "OpenAICompatibleGenerator",
    "PantographBackend",
    "ProblemSpec",
    "ProofCandidate",
    "ScriptedGenerator",
    "SubprocessLeanBackend",
    "VerifiedChain",
    "detect_circular_lean_theorem",
    "extract_candidate_from_text",
    "mine_all_chains",
    "mine_batch",
    "mine_closed_loop_trajectory",
    "parse_axioms_and_audit",
    "to_sft_record",
]
