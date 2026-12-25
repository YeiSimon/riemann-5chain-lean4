"""Pluggable Lean 4 verification backends (subprocess, Pantograph, Kimina)."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Protocol

from .verifiers import LeanVerifier, parse_axioms_and_audit


@dataclass
class GoalStepResult:
    """Structured result for one interactive tactic step."""

    ok: bool
    state_id: Any = None
    goals: list[str] = field(default_factory=list)
    is_solved: bool = False
    error: str = ""
    raw: Any = None


class LeanBackend(Protocol):
    """Protocol implemented by every Lean 4 verification backend."""

    backend_name: str
    supports_interactive_tactics: bool

    def is_available(self) -> bool: ...

    def check_snippet(
        self,
        code: str,
        theorem_name: str | None = None,
        timeout: int = 30,
    ) -> dict[str, Any]: ...


class SubprocessLeanBackend(LeanVerifier):
    """Default stateless CLI backend running `lake env lean` on temp files."""

    backend_name: str = "subprocess"
    supports_interactive_tactics: bool = False

    def check_snippet(
        self,
        code: str,
        theorem_name: str | None = None,
        timeout: int = 30,
    ) -> dict[str, Any]:
        res = super().check_snippet(code, theorem_name=theorem_name, timeout=timeout)
        res["backend"] = self.backend_name
        return res


class PantographBackend:
    """Interactive Lean 4 backend backed by PyPantograph's JSON-RPC server.

    `pantograph` is imported lazily so the package keeps zero mandatory
    third-party dependencies. Pass `server_factory` in tests to inject a mock
    server object.
    """

    backend_name: str = "pantograph"
    supports_interactive_tactics: bool = True

    def __init__(
        self,
        project_dir: Path | None = None,
        imports: list[str] | None = None,
        server_factory: Callable[[], Any] | None = None,
    ) -> None:
        self.project_dir = Path(project_dir) if project_dir is not None else None
        self.imports = list(imports) if imports is not None else ["Init"]
        self._server_factory = server_factory
        self._server: Any = None

    def _get_server(self) -> Any:
        if self._server is not None:
            return self._server
        if self._server_factory is not None:
            self._server = self._server_factory()
            return self._server
        try:
            from pantograph.server import Server  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "PyPantograph is not installed. Install it (e.g. `pip install pantograph`) "
                "or switch backend to `subprocess` / `kimina`."
            ) from exc

        kwargs: dict[str, Any] = {"imports": self.imports}
        if self.project_dir is not None:
            kwargs["project_path"] = str(self.project_dir)
        self._server = Server(**kwargs)
        return self._server

    def is_available(self) -> bool:
        if self._server_factory is not None:
            return True
        try:
            import pantograph.server  # type: ignore[import-not-found] # noqa: F401

            return True
        except ImportError:
            return False

    def start_goal(self, expr: str) -> GoalStepResult:
        """Initialize an interactive goal state for a Lean 4 proposition."""
        server = self._get_server()
        try:
            state = server.goal_start(expr)
            goals = [str(g) for g in getattr(state, "goals", [])]
            is_solved = bool(getattr(state, "is_solved", len(goals) == 0))
            return GoalStepResult(
                ok=True,
                state_id=getattr(state, "state_id", None),
                goals=goals,
                is_solved=is_solved,
                raw=state,
            )
        except Exception as exc:
            return GoalStepResult(ok=False, error=str(exc))

    def run_tactic(self, state: Any, goal_id: int, tactic: str) -> GoalStepResult:
        """Execute a single tactic on `goal_id` within an existing Pantograph state."""
        server = self._get_server()
        try:
            next_state = server.goal_tactic(state, goal_id=goal_id, tactic=tactic)
            goals = [str(g) for g in getattr(next_state, "goals", [])]
            is_solved = bool(getattr(next_state, "is_solved", len(goals) == 0))
            return GoalStepResult(
                ok=True,
                state_id=getattr(next_state, "state_id", None),
                goals=goals,
                is_solved=is_solved,
                raw=next_state,
            )
        except Exception as exc:
            return GoalStepResult(ok=False, error=str(exc))

    def check_snippet(
        self,
        code: str,
        theorem_name: str | None = None,
        timeout: int = 30,
    ) -> dict[str, Any]:
        """Verify a snippet through Pantograph and apply the standard axiom audit."""
        server = self._get_server()
        full_code = code.rstrip() + "\n"
        if theorem_name and "#print axioms" not in full_code:
            full_code += f"\n#print axioms {theorem_name}\n"

        messages: list[str] = []
        stderr_lines: list[str] = []
        returncode = 0
        try:
            if hasattr(server, "check_compile"):
                raw = server.check_compile(full_code)
            elif hasattr(server, "load_sorry"):
                raw = server.load_sorry(full_code)
            else:
                raise RuntimeError("Pantograph server object exposes neither `check_compile` nor `load_sorry`.")
        except Exception as exc:
            audit = parse_axioms_and_audit(returncode=1, stdout="", stderr=str(exc))
            audit["backend"] = self.backend_name
            return audit

        if isinstance(raw, dict):
            stdout_val = str(raw.get("stdout", ""))
            stderr_val = str(raw.get("stderr", ""))
            msgs = raw.get("messages") or []
            for m in msgs:
                text = m.get("data", str(m)) if isinstance(m, dict) else str(m)
                severity = m.get("severity", "") if isinstance(m, dict) else ""
                if severity == "error":
                    returncode = 1
                    stderr_lines.append(text)
                else:
                    messages.append(text)
            if raw.get("ok") is False or raw.get("exit_code", 0) != 0:
                returncode = int(raw.get("exit_code", 1) or 1)
            combined_out = "\n".join(x for x in [stdout_val, *messages] if x)
            combined_err = "\n".join(x for x in [stderr_val, *stderr_lines] if x)
        elif isinstance(raw, list):
            for item in raw:
                item_msgs = getattr(item, "messages", None)
                if item_msgs is None and isinstance(item, dict):
                    item_msgs = item.get("messages", [])
                for m in item_msgs or []:
                    if isinstance(m, dict):
                        text = str(m.get("data", m))
                        severity = str(m.get("severity", ""))
                    else:
                        text = str(getattr(m, "data", m))
                        severity = str(getattr(m, "severity", ""))
                    if severity == "error":
                        returncode = 1
                        stderr_lines.append(text)
                    else:
                        messages.append(text)
                goals = getattr(item, "goals", None)
                if goals is None and isinstance(item, dict):
                    goals = item.get("goals")
                if goals:
                    # Unsolved goal left by `load_sorry` means the proof is incomplete.
                    messages.append("declaration uses 'sorry'")
            combined_out = "\n".join(messages)
            combined_err = "\n".join(stderr_lines)
        else:
            combined_out = str(raw)
            combined_err = ""

        # If axioms were not emitted by stdout, try `env_inspect` if available.
        if (
            theorem_name
            and "depends on axioms:" not in combined_out
            and hasattr(server, "env_inspect")
        ):
            try:
                info = server.env_inspect(theorem_name)
                if isinstance(info, dict) and info.get("axioms"):
                    axioms_str = ", ".join(str(a) for a in info["axioms"])
                    combined_out = (combined_out + f"\n'{theorem_name}' depends on axioms: [{axioms_str}]").strip()
            except Exception:
                pass

        audit = parse_axioms_and_audit(returncode=returncode, stdout=combined_out, stderr=combined_err)
        audit["backend"] = self.backend_name
        return audit


class KiminaServerBackend:
    """HTTP client backend for a Kimina Lean Server (`POST /api/check`).

    Uses only the Python standard library (`urllib.request`). Inject `opener`
    in tests to avoid real network calls.
    """

    backend_name: str = "kimina"
    supports_interactive_tactics: bool = False

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8000",
        api_key: str | None = None,
        timeout: int = 30,
        opener: Callable[..., Any] | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self._opener = opener or urllib.request.urlopen

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def is_available(self) -> bool:
        req = urllib.request.Request(f"{self.base_url}/health", headers=self._headers(), method="GET")
        try:
            with self._opener(req, timeout=min(self.timeout, 5)) as resp:
                status = getattr(resp, "status", 200)
                return 200 <= int(status) < 300
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            return False

    def check_snippet(
        self,
        code: str,
        theorem_name: str | None = None,
        timeout: int = 30,
    ) -> dict[str, Any]:
        full_code = code.rstrip() + "\n"
        if theorem_name and "#print axioms" not in full_code:
            full_code += f"\n#print axioms {theorem_name}\n"

        payload = json.dumps(
            {
                "snippets": [{"id": theorem_name or "check", "code": full_code}],
                "timeout": timeout,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/api/check",
            data=payload,
            headers=self._headers(),
            method="POST",
        )
        try:
            with self._opener(req, timeout=timeout) as resp:
                raw_body = resp.read().decode("utf-8")
            data = json.loads(raw_body)
        except Exception as exc:
            audit = parse_axioms_and_audit(returncode=1, stdout="", stderr=str(exc))
            audit["backend"] = self.backend_name
            return audit

        results = data.get("results") if isinstance(data, dict) else None
        if not results:
            audit = parse_axioms_and_audit(returncode=1, stdout="", stderr="Empty response from Kimina server.")
            audit["backend"] = self.backend_name
            return audit

        entry = results[0]
        response_obj = entry.get("response") or {}
        messages = response_obj.get("messages") or []
        sorries = response_obj.get("sorries") or []
        stdout_lines: list[str] = []
        stderr_lines: list[str] = []
        has_error = bool(entry.get("error"))
        if entry.get("error"):
            stderr_lines.append(str(entry["error"]))

        for msg in messages:
            severity = str(msg.get("severity", ""))
            text = str(msg.get("data", ""))
            if severity == "error":
                has_error = True
                stderr_lines.append(text)
            else:
                stdout_lines.append(text)

        if sorries:
            stdout_lines.append("declaration uses 'sorry'")

        returncode = 1 if has_error else 0
        audit = parse_axioms_and_audit(
            returncode=returncode,
            stdout="\n".join(stdout_lines),
            stderr="\n".join(stderr_lines),
        )
        audit["backend"] = self.backend_name
        return audit
