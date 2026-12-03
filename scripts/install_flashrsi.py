#!/usr/bin/env python3
"""Install the WorkBuddy adapter + med_ebm benchmark into a FlashRSI checkout.

The script is idempotent: running it twice makes no further edits. Every edit is
anchored on an exact string, so a mismatch fails loudly instead of producing a
half-patched tree.

Usage:
    python scripts/install_flashrsi.py /path/to/FlashRSI
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _copy_tree(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    print(f"  copied {src.relative_to(ROOT)} -> {dst}")


def _copy_file(src: Path, dst: Path) -> None:
    shutil.copyfile(src, dst)
    print(f"  copied {src.relative_to(ROOT)} -> {dst}")


def _replace(path: Path, old: str, new: str, *, label: str) -> None:
    text = path.read_text(encoding="utf-8")
    if new in text:
        print(f"  ok (already present): {label}")
        return
    if old not in text:
        raise SystemExit(
            f"  FAILED: anchor not found for {label} in {path}.\n"
            "  This FlashRSI revision differs from the pinned one; see README."
        )
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    print(f"  edited: {label}")


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    target = Path(sys.argv[1]).expanduser().resolve()
    if not (target / "flashrsi" / "runner.py").is_file():
        raise SystemExit(f"not a FlashRSI checkout: {target}")

    print("[1/5] copy adapter and benchmark")
    _copy_tree(ROOT / "adapter/agents/workbuddy", target / "flashrsi/agents/workbuddy")
    _copy_file(ROOT / "adapter/integrations/workbuddy.py",
               target / "flashrsi/integrations/workbuddy.py")
    _copy_tree(ROOT / "benchmark/med_ebm", target / "flashrsi/benchmarks/med_ebm")
    _copy_file(ROOT / "scripts/fetch_med_ebm_data.py", target / "scripts/fetch_med_ebm_data.py")

    print("[2/5] register the agent")
    _replace(
        target / "flashrsi/agents/__init__.py",
        "from flashrsi.agents.pi_agent import Pi, PiAgent",
        "from flashrsi.agents.pi_agent import Pi, PiAgent\n"
        "from flashrsi.agents.workbuddy import WorkBuddy",
        label="agents/__init__.py import",
    )
    _replace(
        target / "flashrsi/agents/__init__.py",
        '    "PiAgent",',
        '    "PiAgent",\n    "WorkBuddy",',
        label="agents/__init__.py __all__",
    )

    print("[3/5] register the benchmark")
    _replace(
        target / "flashrsi/benchmarks/__init__.py",
        "from flashrsi.benchmarks.math import MATH",
        "from flashrsi.benchmarks.math import MATH\n"
        "from flashrsi.benchmarks.med_ebm import MedEBM",
        label="benchmarks/__init__.py import",
    )
    _replace(
        target / "flashrsi/benchmarks/__init__.py",
        '    "MATH",',
        '    "MATH",\n    "MedEBM",',
        label="benchmarks/__init__.py __all__",
    )

    print("[4/5] register in runner")
    _replace(
        target / "flashrsi/runner.py",
        "    Pi,\n)",
        "    Pi,\n    WorkBuddy,\n)",
        label="runner.py WorkBuddy import",
    )
    _replace(
        target / "flashrsi/runner.py",
        "    MATH,\n",
        "    MATH,\n    MedEBM,\n",
        label="runner.py MedEBM import",
    )
    _replace(
        target / "flashrsi/runner.py",
        '    "opencode": OpenCode,\n}',
        '    "opencode": OpenCode,\n    "workbuddy": WorkBuddy,\n}',
        label="runner.py _AGENTS entry",
    )
    _replace(
        target / "flashrsi/runner.py",
        '    "supergpqa": SuperGPQA,\n',
        '    "supergpqa": SuperGPQA,\n    "med_ebm": MedEBM,\n',
        label="runner.py _BENCHMARKS entry",
    )
    _replace(
        target / "flashrsi/runner.py",
        "    if _supplied_context(config.benchmark):\n"
        "        from flashrsi.integrations.supplied_context import bind\n\n"
        "        bind(target)",
        "    if config.agent.name == \"workbuddy\":\n"
        "        from flashrsi.integrations.workbuddy import bind as bind_workbuddy\n\n"
        "        bind_workbuddy(target)\n"
        "    elif _supplied_context(config.benchmark):\n"
        "        from flashrsi.integrations.supplied_context import bind\n\n"
        "        bind(target)",
        label="runner.py execution binding",
    )

    print("[5/5] adjust startup checks")
    _replace(
        target / "flashrsi/_startup.py",
        '"supergpqa",\n    } or (',
        '"supergpqa",\n        "med_ebm",\n    } or (',
        label="_startup.py supplied-context set",
    )
    _replace(
        target / "flashrsi/_startup.py",
        "    if _requires_docker(benchmark):",
        "    if _requires_docker(benchmark) and config.agent.get(\"name\") != \"workbuddy\":",
        label="_startup.py docker check",
    )

    print("\ndone. Next: copy configs/med_ebm_workbuddy.yaml next to your FlashRSI run, "
          "install saas-workbuddy's dependencies, and point agent.workbuddy.python at its venv.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())