#!/usr/bin/env python3
"""Mine and verify all 7 pure-math 5-chain trajectories live against Lean 4.33.1."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from riemann_5chain import LeanVerifier, mine_all_chains, to_sft_record


def main() -> int:
    lean_v = LeanVerifier(REPO / "lean4")
    if not lean_v.is_available():
        print(f"ERROR: Lean 4 `lake` binary unavailable at {lean_v.lake_bin}", file=sys.stderr)
        return 2

    chains = mine_all_chains(lean_v)
    n_pass = sum(1 for c in chains if c.verifier_passed)

    data_dir = REPO / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    jsonl_path = data_dir / "verified_5chains.jsonl"
    with jsonl_path.open("w", encoding="utf-8") as f:
        for ch in chains:
            f.write(json.dumps(to_sft_record(ch), ensure_ascii=False) + "\n")

    summary_path = data_dir / "audit_summary.json"
    summary_path.write_text(
        json.dumps(
            {
                "lean_toolchain": "leanprover/lean4:v4.33.1",
                "total_chains": len(chains),
                "verified_passed": n_pass,
                "chains": [c.to_dict() for c in chains],
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    lines = [
        "# Verification Report — `riemann-5chain-lean4`",
        "",
        f"- **Toolchain:** `leanprover/lean4:v4.33.1` (pure Core, zero Mathlib)",
        f"- **Verified trajectories:** **`{n_pass} / {len(chains)}`**",
        f"- **JSONL output:** `data/verified_5chains.jsonl`",
        "",
        "| ID | Chain Type | Steps | Status | Verdict |",
        "| :--- | :--- | :---: | :---: | :--- |",
    ]
    for c in chains:
        badge = "PASS" if c.verifier_passed else "FAIL"
        lines.append(f"| `{c.chain_id}` | `{c.chain_type}` | {len(c.steps)} | {badge} | {c.final_verdict} |")

    (REPO / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Mined {len(chains)} chains, passed={n_pass}/{len(chains)}")
    return 0 if n_pass == len(chains) else 1


if __name__ == "__main__":
    raise SystemExit(main())
