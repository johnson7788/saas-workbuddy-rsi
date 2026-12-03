"""Headless run of the saas-workbuddy (pi) evidence app for one FlashRSI task.

Executed with the saas-workbuddy virtualenv interpreter so ``pi_coding_agent`` is
importable. Reads the task prompt plus the FlashRSI Snapshot's prompt/skill
files, starts a fresh pi session with them, waits for the answer, and writes a
JSON result for the adapter.

Usage (internal):
    python run_session.py --prompt-file P --app-prompt A --skill-dir S \
        --models-json M --model deepseek/deepseek-v4-flash \
        --app-id evidence --mode-id evidence --skill-name evidence-qa --out O
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import tempfile
from pathlib import Path


def _assistant_text(message: object) -> str:
    content = getattr(message, "content", None)
    if isinstance(content, str):
        return content
    parts: list[str] = []
    if isinstance(content, list):
        for part in content:
            text = getattr(part, "text", None)
            if isinstance(text, str):
                parts.append(text)
    return "".join(parts)


def _assistant_usage(message: object) -> dict:
    usage = getattr(message, "usage", None)
    if usage is None:
        return {}
    # Map to the canonical keys FlashRSI's usage accounting understands.
    mapping = {
        "input": "input_tokens",
        "output": "output_tokens",
        "cache_read": "cache_read_input_tokens",
        "cache_write": "cache_write_input_tokens",
        "total_tokens": "total_tokens",
    }
    data = {}
    for source, target in mapping.items():
        value = getattr(usage, source, None)
        if isinstance(value, (int, float)):
            data[target] = int(value)
    return data


async def _run(args: argparse.Namespace) -> dict:
    from pi_coding_agent.bootstrap import BootstrapOptions, bootstrap

    work = Path(tempfile.mkdtemp(prefix="wb-task-"))
    agent_dir = work / ".agent"
    agent_dir.mkdir()
    if args.models_json and Path(args.models_json).is_file():
        shutil.copy(args.models_json, agent_dir / "models.json")
    skills_root = agent_dir / "skills"
    skills_root.mkdir()
    if args.skill_dir and Path(args.skill_dir).is_dir():
        for child in Path(args.skill_dir).iterdir():
            if child.is_dir() and (child / "SKILL.md").is_file():
                shutil.copytree(child, skills_root / child.name)

    app_prompt = ""
    if args.app_prompt and Path(args.app_prompt).is_file():
        app_prompt = Path(args.app_prompt).read_text(encoding="utf-8")

    options = BootstrapOptions(
        cwd=str(work),
        agent_dir=str(agent_dir),
        model_pattern=args.model,
        api_key=os.environ.get("PI_API_KEY"),
        app_prompt=app_prompt,
        app_id=args.app_id,
        mode_id=args.mode_id,
        app_skills=(args.skill_name,) if args.skill_name else None,
        include_home_skills=False,
        no_skills=False,
        with_runtime=False,
    )
    boot = await bootstrap(options)
    session = boot.session
    prompt = Path(args.prompt_file).read_text(encoding="utf-8")
    await session.prompt(prompt)
    await session.wait_for_idle()

    text = ""
    usage: dict = {}
    for message in reversed(session.messages):
        if getattr(message, "role", None) == "assistant":
            candidate = _assistant_text(message)
            if candidate.strip():
                text = candidate
                usage = _assistant_usage(message)
                break
    return {"ok": True, "answer": text, "usage": usage}


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--prompt-file", required=True)
    parser.add_argument("--app-prompt", default="")
    parser.add_argument("--skill-dir", default="")
    parser.add_argument("--models-json", default="")
    parser.add_argument("--model", required=True)
    parser.add_argument("--app-id", default="evidence")
    parser.add_argument("--mode-id", default="evidence")
    parser.add_argument("--skill-name", default="evidence-qa")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    try:
        result = await asyncio.wait_for(_run(args), timeout=900)
    except Exception as error:  # noqa: BLE001 - report, never crash the parent
        result = {"ok": False, "error": f"{type(error).__name__}: {error}"}
    Path(args.out).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))