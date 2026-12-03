"""Run the saas-workbuddy evidence app headlessly as a FlashRSI target.

The adapter starts a fresh pi session (through the saas-workbuddy virtualenv)
for every task, injecting this Snapshot's prompt and skill files as the
session's app composition. It needs no container: the pi session runs on the
host, and only the model endpoint is contacted.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from flashrsi._records import _redact, _secrets
from flashrsi.core import Agent, Trajectory

_HELPER = Path(__file__).with_name("runtime") / "run_session.py"


class WorkBuddy(Agent):
    """Headless saas-workbuddy (pi) evidence app with versioned resources."""

    name = "workbuddy"
    description = "Headless saas-workbuddy (pi) agent; evidence app composition."
    instruction_file = "prompts/system.md"

    async def _run(self, prompt: str, working_dir: Path | None = None) -> Trajectory:
        config = self.config
        llm = config.get("llm") or {}
        options = config.get("workbuddy") or {}
        python = str(options.get("python") or "").strip()
        if not python:
            return Trajectory(
                status="error",
                error_message="agent.workbuddy.python must point at the saas-workbuddy venv",
            )
        model = str(llm.get("model_name") or "").strip()
        if not model:
            return Trajectory(status="error", error_message="agent.llm.model_name is required")
        api_key = llm.get("api_key")
        if not api_key:
            return Trajectory(status="error", error_message="agent.llm.api_key is required")

        timeout = float(options.get("timeout", 900))
        app_id = str(options.get("app_id", "evidence"))
        mode_id = str(options.get("mode_id", "evidence"))
        skill_name = str(options.get("skill_name", "evidence-qa"))
        models_json = str(options.get("models_json") or "")
        secrets = sorted(
            set(_secrets(os.environ) + _secrets(config)), key=len, reverse=True
        )

        with TemporaryDirectory(prefix="flashrsi-workbuddy-") as temporary:
            root = Path(temporary)
            prompt_file = root / "prompt.txt"
            prompt_file.write_text(prompt, encoding="utf-8")
            out_file = root / "result.json"
            command = [
                python,
                str(_HELPER),
                "--prompt-file",
                str(prompt_file),
                "--app-prompt",
                str(self.files_dir / "prompts" / "system.md"),
                "--skill-dir",
                str(self.files_dir / "skills"),
                "--models-json",
                models_json,
                "--model",
                model,
                "--app-id",
                app_id,
                "--mode-id",
                mode_id,
                "--skill-name",
                skill_name,
                "--out",
                str(out_file),
            ]
            environment = dict(os.environ)
            environment["PI_API_KEY"] = str(api_key)
            environment.setdefault("NO_COLOR", "1")
            process = await asyncio.create_subprocess_exec(
                *command,
                cwd=str(root),
                env=environment,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                stdout, stderr = await asyncio.wait_for(
                    process.communicate(), timeout=timeout
                )
            except TimeoutError:
                process.kill()
                await process.wait()
                return Trajectory(
                    status="error",
                    error_message=f"saas-workbuddy session timed out after {timeout:.0f}s",
                )
            if not out_file.is_file():
                detail = _redact(
                    (stderr or b"").decode("utf-8", "replace")[-2000:], secrets
                )
                return Trajectory(
                    status="error",
                    error_message=(
                        f"saas-workbuddy session exited {process.returncode}: {detail}"
                    ),
                )
            payload = json.loads(out_file.read_text(encoding="utf-8"))
            if not payload.get("ok"):
                return Trajectory(
                    status="error",
                    error_message=_redact(str(payload.get("error") or "unknown"), secrets),
                )
            answer = _redact(str(payload.get("answer") or ""), secrets)
            usage = payload.get("usage") or {}
            if not isinstance(usage, dict):
                usage = {}
            return Trajectory(output=answer, usage=usage)


__all__ = ["WorkBuddy"]