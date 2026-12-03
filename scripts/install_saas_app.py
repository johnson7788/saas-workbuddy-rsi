#!/usr/bin/env python3
"""Install the evidence app into a saas-workbuddy checkout (for the UI catalog).

Only ``apps.py`` gains a new constant and one tuple entry; no existing code is
modified. The evidence skill is copied into the agent skills directory so
interactive sessions can use it.

Usage:
    python scripts/install_saas_app.py /path/to/saas-workbuddy
    python scripts/install_saas_app.py /path/to/saas-workbuddy --skill-dir ~/.pi/agent/skills
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "saas_workbuddy" / "evidence_app.py"


def _constant_text() -> str:
    text = SOURCE.read_text(encoding="utf-8")
    marker = "EVIDENCE = App("
    index = text.find(marker)
    if index < 0:
        raise SystemExit(f"{SOURCE} does not contain the EVIDENCE constant")
    return text[index:].rstrip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbuddy", help="saas-workbuddy checkout path")
    parser.add_argument("--skill-dir", default=str(Path.home() / ".pi/agent/skills"))
    args = parser.parse_args()

    repo = Path(args.workbuddy).expanduser().resolve()
    apps = repo / "packages/pi-server/src/pi_server/apps.py"
    if not apps.is_file():
        raise SystemExit(f"apps.py not found under {repo}")

    text = apps.read_text(encoding="utf-8")
    if "EVIDENCE = App(" in text:
        print("app already installed; leaving apps.py untouched")
    else:
        block = _constant_text()
        anchor = "APPS: tuple[App, ...] = ("
        if anchor not in text:
            raise SystemExit("could not find the APPS tuple in apps.py")
        text = text.replace(anchor, block + "\n\n" + anchor, 1)
        text = text.replace("    PATIENT,\n)", "    PATIENT,\n    EVIDENCE,\n)", 1)
        apps.write_text(text, encoding="utf-8")
        print(f"added EVIDENCE to {apps}")

    skill_dir = Path(args.skill_dir).expanduser() / "evidence-qa"
    skill_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(
        ROOT / "saas_workbuddy/skills/evidence-qa/SKILL.md",
        skill_dir / "SKILL.md",
    )
    print(f"installed skill -> {skill_dir / 'SKILL.md'}")
    print("restart the server to pick up the app (single mode reads apps.py directly).")
    return 0


if __name__ == "__main__":
    sys.exit(main())