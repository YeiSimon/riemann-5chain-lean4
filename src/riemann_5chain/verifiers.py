"""Real Lean 4.33.1 kernel verifier and circular-premise static auditor."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

STANDARD_AXIOMS: frozenset[str] = frozenset({"propext", "Classical.choice", "Quot.sound"})
FORBIDDEN_AXIOMS: frozenset[str] = frozenset({"sorryAx", "Lean.ofReduceBool", "Lean.trustCompiler"})


def detect_circular_lean_theorem(code: str) -> dict[str, Any]:
    """Catch Lean 4 'conditional bridge' circular premise-conclusion traps.

    Flags theorems declaring an unconstrained `{P : Prop}` / `(P : Prop)` parameter
    and either accepting `(h : P)` directly or `(h : ... -> P)` and returning `P`
    in the conclusion type.
    """
    m = re.search(r"\btheorem\s+[A-Za-z0-9_'.]+\s*(.*?)\s*(?::=|\bwhere\b)", code, flags=re.DOTALL)
    if not m:
        return {"is_circular": False, "suspicious_props": [], "reason": "No theorem declaration found."}

    header = m.group(1)
    prop_params = re.findall(r"[\{\(]\s*([A-Za-z_][A-Za-z0-9_']*)\s*:\s*Prop\s*[\}\)]", header)
    if not prop_params:
        return {"is_circular": False, "suspicious_props": [], "reason": "No free Prop parameters."}

    depth = 0
    split_idx = -1
    for i, ch in enumerate(header):
        if ch in "({[":
            depth += 1
        elif ch in ")}]":
            depth = max(0, depth - 1)
        elif ch == ":" and depth == 0:
            split_idx = i
    if split_idx == -1:
        return {"is_circular": False, "suspicious_props": [], "reason": "Could not locate conclusion colon."}

    binders = header[:split_idx]
    conclusion = header[split_idx + 1 :]
    hyp_types = re.findall(r"\(\s*[^:()]+:\s*([^()]+(?:\([^()]*\)[^()]*)*)\)", binders)

    suspicious: list[str] = []
    reasons: list[str] = []
    for prop in prop_params:
        if re.search(rf"\b{re.escape(prop)}\b", conclusion) is None:
            continue
        for htype in hyp_types:
            ht = htype.strip()
            if re.fullmatch(rf"{re.escape(prop)}", ht):
                suspicious.append(prop)
                reasons.append(f"Free Prop `{prop}` is passed verbatim as hypothesis `(h : {prop})` and returned.")
                break
            if re.search(rf"(?:→|->)\s*{re.escape(prop)}\s*$", ht):
                suspicious.append(prop)
                reasons.append(f"Free Prop `{prop}` is discharged by unproved implication hypothesis `({ht})`.")
                break

    unique_props = sorted(set(suspicious))
    return {
        "is_circular": bool(unique_props),
        "suspicious_props": unique_props,
        "reason": "; ".join(reasons) if reasons else "No circular premise detected.",
    }


def parse_axioms_and_audit(returncode: int, stdout: str, stderr: str) -> dict[str, Any]:
    """Parse `#print axioms` output and enforce the standard-axiom allowlist."""
    out = stdout or ""
    err = stderr or ""
    axioms: list[str] = []
    m = re.search(r"depends on axioms:\s*\[([^\]]*)\]", out, flags=re.DOTALL)
    if m:
        raw = m.group(1).strip()
        if raw:
            axioms = [tok.strip() for tok in raw.split(",") if tok.strip()]

    has_sorry = ("sorryAx" in axioms) or ("declaration uses 'sorry'" in (out + err))
    has_trust = any(a in FORBIDDEN_AXIOMS for a in axioms if a != "sorryAx")
    clean_axioms = (returncode == 0) and (not has_sorry) and (not has_trust) and all(
        a in STANDARD_AXIOMS for a in axioms
    )
    return {
        "ok": returncode == 0,
        "exit_code": int(returncode),
        "stdout": out.strip(),
        "stderr": err.strip(),
        "axioms": axioms,
        "has_sorry": bool(has_sorry),
        "has_trust_compiler": bool(has_trust),
        "clean_axioms": bool(clean_axioms),
    }


class LeanVerifier:
    """Invokes Lean 4.33.1 via `lake env lean` on isolated temporary files."""

    def __init__(self, project_dir: Path, lake_bin: Path | None = None) -> None:
        self.project_dir = Path(project_dir)
        self.lake_bin = Path(lake_bin) if lake_bin is not None else Path(os.path.expanduser("~/.elan/bin/lake"))

    def is_available(self) -> bool:
        try:
            r = subprocess.run(
                [str(self.lake_bin), "--version"],
                cwd=self.project_dir,
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            return r.returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False

    def check_snippet(self, code: str, theorem_name: str | None = None, timeout: int = 30) -> dict[str, Any]:
        full_code = code.rstrip() + "\n"
        if theorem_name:
            full_code += f"\n#print axioms {theorem_name}\n"

        with tempfile.TemporaryDirectory(prefix="riemann5c_") as td:
            tmp_file = Path(td) / "Check.lean"
            tmp_file.write_text(full_code, encoding="utf-8")
            try:
                proc = subprocess.run(
                    [str(self.lake_bin), "env", "lean", str(tmp_file)],
                    cwd=self.project_dir,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    check=False,
                )
            except (OSError, subprocess.SubprocessError) as exc:
                return {
                    "ok": False,
                    "exit_code": -1,
                    "stdout": "",
                    "stderr": str(exc),
                    "axioms": [],
                    "has_sorry": False,
                    "has_trust_compiler": False,
                    "clean_axioms": False,
                }

        return parse_axioms_and_audit(
            returncode=proc.returncode,
            stdout=proc.stdout or "",
            stderr=proc.stderr or "",
        )
