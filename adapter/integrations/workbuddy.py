"""Host-side execution for the saas-workbuddy evidence app.

The pi session runs on the host (the saas-workbuddy virtualenv owns its
dependencies), so this integration bypasses the container-based
``supplied_context`` executor while keeping the same benchmark contract.
"""

from __future__ import annotations


async def _solve(agent, task):
    # The adapter starts a fresh pi session per task; no shared conversation or
    # container is involved, so the task question is the whole input.
    return await agent.run(task.question)


def bind(agent) -> None:
    agent._env_runner = _solve
