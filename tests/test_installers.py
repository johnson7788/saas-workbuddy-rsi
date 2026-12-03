"""Offline tests for the two installers (no FlashRSI/saas-workbuddy needed).

They build minimal fixture trees containing the exact anchors the installers
look for, then assert: edits are applied, files stay syntactically valid, and a
second run is a no-op.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _flashrsi_fixture(tmp_path: Path) -> Path:
    tree = tmp_path / "FlashRSI"
    _write(
        tree / "flashrsi/runner.py",
        "from flashrsi.agents import (\n    Pi,\n)\n"
        "from flashrsi.benchmarks import (\n    MATH,\n)\n"
        "_AGENTS = {\n    \"opencode\": OpenCode,\n}\n"
        "_BENCHMARKS = {\n    \"supergpqa\": SuperGPQA,\n}\n"
        "def _bind(config, target):\n"
        "    if _supplied_context(config.benchmark):\n"
        "        from flashrsi.integrations.supplied_context import bind\n\n"
        "        bind(target)\n",
    )
    _write(
        tree / "flashrsi/_startup.py",
        "_CONTAINERS = {\"x\"}\n"
        "def _supplied_context(benchmark):\n"
        "    return benchmark.name in {\n        \"supergpqa\",\n    } or (\n"
        "        benchmark.name == \"hotpotqa\"\n    )\n"
        "async def _preflight(config):\n"
        "    if _requires_docker(benchmark):\n"
        "        await _check_docker(name, benchmark)\n",
    )
    _write(
        tree / "flashrsi/agents/__init__.py",
        "from flashrsi.agents.pi_agent import Pi, PiAgent\n"
        "__all__ = [\n    \"Pi\",\n    \"PiAgent\",\n]\n",
    )
    _write(
        tree / "flashrsi/benchmarks/__init__.py",
        "from flashrsi.benchmarks.math import MATH\n"
        "__all__ = [\n    \"MATH\",\n]\n",
    )
    (tree / "flashrsi/integrations").mkdir(parents=True, exist_ok=True)
    (tree / "scripts").mkdir(parents=True, exist_ok=True)
    return tree


def test_flashrsi_installer_is_idempotent(tmp_path: Path) -> None:
    tree = _flashrsi_fixture(tmp_path)
    first = subprocess.run(
        [sys.executable, str(ROOT / "scripts/install_flashrsi.py"), str(tree)],
        capture_output=True, text=True, check=True,
    )
    assert "edited" in first.stdout
    runner = (tree / "flashrsi/runner.py").read_text()
    assert "WorkBuddy" in runner and "MedEBM" in runner
    assert '"workbuddy": WorkBuddy' in runner and '"med_ebm": MedEBM' in runner
    assert 'config.agent.name == "workbuddy"' in runner
    startup = (tree / "flashrsi/_startup.py").read_text()
    assert '"med_ebm"' in startup and '!= "workbuddy"' in startup
    assert (tree / "flashrsi/agents/workbuddy/components.yaml").is_file()
    assert (tree / "flashrsi/benchmarks/med_ebm/__init__.py").is_file()

    before = {p: p.read_text() for p in tree.rglob("*.py")}
    second = subprocess.run(
        [sys.executable, str(ROOT / "scripts/install_flashrsi.py"), str(tree)],
        capture_output=True, text=True, check=True,
    )
    assert "already present" in second.stdout
    after = {p: p.read_text() for p in tree.rglob("*.py")}
    assert before == after


def test_saas_app_installer_inserts_constant(tmp_path: Path) -> None:
    repo = tmp_path / "workbuddy"
    apps = repo / "packages/pi-server/src/pi_server/apps.py"
    _write(apps, "from dataclasses import dataclass\n\nAPPS: tuple[App, ...] = (\n    PATIENT,\n)\n")
    skills = tmp_path / "skills"
    first = subprocess.run(
        [sys.executable, str(ROOT / "scripts/install_saas_app.py"), str(repo),
         "--skill-dir", str(skills)],
        capture_output=True, text=True, check=True,
    )
    assert "added EVIDENCE" in first.stdout
    text = apps.read_text()
    assert "EVIDENCE = App(" in text and "    EVIDENCE,\n)" in text
    assert (skills / "evidence-qa/SKILL.md").is_file()
    subprocess.run(
        ["python3", "-m", "py_compile", str(apps)], check=True,
    )

    second = subprocess.run(
        [sys.executable, str(ROOT / "scripts/install_saas_app.py"), str(repo),
         "--skill-dir", str(skills)],
        capture_output=True, text=True, check=True,
    )
    assert "already installed" in second.stdout
