"""Pluggable proof-candidate generators (scripted & OpenAI-compatible HTTP)."""

from __future__ import annotations

import json
import os
import re
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable, Protocol


@dataclass
class ProofCandidate:
    """One candidate proof attempt produced by an LLM or scripted fixture."""

    thought: str
    lean_code: str
    theorem_name: str | None = None
    raw_response: str = ""
    model: str = ""


class CandidateGenerator(Protocol):
    """Protocol implemented by all candidate proof generators."""

    def generate(
        self,
        prompt: str,
        feedback: str | None = None,
        attempt: int = 1,
    ) -> ProofCandidate: ...


def extract_candidate_from_text(
    text: str,
    default_theorem_name: str | None = None,
    model: str = "",
) -> ProofCandidate:
    """Extract optional `<think>` reasoning and the first Lean code block."""
    think_match = re.search(r"<think>(.*?)</think>", text, flags=re.DOTALL)
    thought = think_match.group(1).strip() if think_match else ""

    code_match = re.search(r"```(?:lean4?|lean)\s*\n(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)
    if not code_match:
        code_match = re.search(r"```\s*\n(.*?)```", text, flags=re.DOTALL)
    lean_code = code_match.group(1).strip() if code_match else text.strip()

    theorem_name = default_theorem_name
    if not theorem_name:
        thm_match = re.search(r"\btheorem\s+([A-Za-z0-9_'.]+)", lean_code)
        if thm_match:
            theorem_name = thm_match.group(1)

    return ProofCandidate(
        thought=thought,
        lean_code=lean_code,
        theorem_name=theorem_name,
        raw_response=text,
        model=model,
    )


class ScriptedGenerator:
    """Deterministic generator popping from a preset list of ProofCandidates."""

    def __init__(self, candidates: list[ProofCandidate]) -> None:
        if not candidates:
            raise ValueError("ScriptedGenerator requires at least one candidate.")
        self._candidates = list(candidates)
        self._idx = 0

    def generate(
        self,
        prompt: str,
        feedback: str | None = None,
        attempt: int = 1,
    ) -> ProofCandidate:
        if self._idx < len(self._candidates):
            cand = self._candidates[self._idx]
            self._idx += 1
            return cand
        return self._candidates[-1]


class OpenAICompatibleGenerator:
    """Pure-stdlib client for any OpenAI-compatible `/chat/completions` endpoint.

    Works with OpenAI, DeepSeek, Gemini OpenAI-compatibility endpoints, vLLM,
    and local Ollama (`http://localhost:11434/v1`).
    """

    def __init__(
        self,
        model: str,
        base_url: str = "http://localhost:11434/v1",
        api_key: str | None = None,
        api_key_env: str | None = None,
        temperature: float = 0.6,
        timeout: int = 180,
        opener: Callable[..., Any] | None = None,
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        if api_key is not None:
            self.api_key = api_key
        elif api_key_env and os.getenv(api_key_env):
            self.api_key = os.getenv(api_key_env)
        else:
            self.api_key = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY")
        self.temperature = temperature
        self.timeout = timeout
        self._opener = opener or urllib.request.urlopen

    def build_messages(self, prompt: str, feedback: str | None = None, attempt: int = 1) -> list[dict[str, str]]:
        system_msg = (
            "You are a Lean 4.33.1 theorem prover. Respond with a concise reasoning block "
            "wrapped in <think>...</think> followed by a single ```lean code block containing "
            "a complete proof with zero `sorry`, zero `native_decide`, and zero circular "
            "hypothesis assumptions."
        )
        user_content = prompt.strip()
        if feedback:
            user_content += (
                f"\n\n[Verification Feedback from Attempts 1..{attempt - 1}]\n"
                f"{feedback.strip()}\n\n"
                "Fix the issue above and return a corrected proof inside <think>...</think> and ```lean ... ```."
            )
        return [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": user_content},
        ]

    def generate(
        self,
        prompt: str,
        feedback: str | None = None,
        attempt: int = 1,
    ) -> ProofCandidate:
        messages = self.build_messages(prompt, feedback=feedback, attempt=attempt)
        payload = json.dumps(
            {
                "model": self.model,
                "messages": messages,
                "temperature": self.temperature,
            }
        ).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "riemann-5chain-lean4/0.2",
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=payload,
            headers=headers,
            method="POST",
        )
        with self._opener(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        msg = data["choices"][0]["message"]
        content = msg.get("content") or ""
        reasoning = msg.get("reasoning_content") or msg.get("reasoning") or ""
        cand = extract_candidate_from_text(content, model=self.model)
        if not cand.thought and reasoning:
            cand.thought = str(reasoning).strip()[:1200]
        return cand
