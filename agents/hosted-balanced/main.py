"""
Hosted balanced agent — Microsoft Agent Framework (Python)

Uses the support-toolbox MCP endpoint to discover and load skills at runtime.
The model decides when to call load_skill(); skill content never lives in this code.

Env vars (required):
  FOUNDRY_PROJECT_ENDPOINT      e.g. https://<acct>.services.ai.azure.com/api/projects/<proj>
  FOUNDRY_MODEL_DEPLOYMENT_NAME e.g. router-balanced
  TOOLBOX_NAME                  e.g. support-toolbox

Env vars (optional — set by Foundry hosted runtime):
  FOUNDRY_AGENT_RUNTIME         any value → switches to ManagedIdentityCredential
"""

import asyncio
import os
import sys
from pathlib import Path

def _add_local_env_config_path() -> None:
    """
    In local repo runs, allow importing scripts/env_config.py.
    In hosted runs (/app/main.py), this path won't exist and we skip it.
    """
    main_path = Path(__file__).resolve()
    for parent in main_path.parents:
        scripts_dir = parent / "scripts"
        if (scripts_dir / "env_config.py").exists():
            sys.path.insert(0, str(scripts_dir))
            return


_add_local_env_config_path()

from azure.identity import DefaultAzureCredential, ManagedIdentityCredential
from agent_framework import Agent
from agent_framework.foundry import FoundryChatClient
from agent_framework_foundry_hosting import ResponsesHostServer

from toolbox_mcp import ToolboxMCPClient


def _credential():
    if os.environ.get("FOUNDRY_AGENT_RUNTIME"):
        return ManagedIdentityCredential()
    return DefaultAzureCredential()


def _resolve(*keys: str, default: str | None = None) -> str:
    """Read from process env, then env_config (if present), then default."""
    for key in keys:
        value = os.environ.get(key)
        if value:
            return value

    try:
        from env_config import resolve_value
    except ImportError:
        resolve_value = None

    if resolve_value is not None:
        try:
            return resolve_value(*keys, default=default)
        except ValueError:
            pass

    if default is not None:
        return default

    expected = ", ".join(keys)
    raise RuntimeError(f"Required env var not set. Expected one of: {expected}.")


async def main() -> None:
    project_endpoint = _resolve("FOUNDRY_PROJECT_ENDPOINT", "AZURE_AI_PROJECT_ENDPOINT")
    model = _resolve("FOUNDRY_MODEL_DEPLOYMENT_NAME", default="router-balanced")
    toolbox_name = _resolve("TOOLBOX_NAME", default="support-toolbox")

    credential = _credential()

    # Connect to the toolbox MCP endpoint and discover available skills.
    # Skills are exposed as MCP resources (skill://<name>/SKILL.md).
    toolbox = ToolboxMCPClient(
        project_endpoint=project_endpoint,
        toolbox_name=toolbox_name,
        credential=credential,
    )
    await toolbox.connect()

    # Skill names + one-line descriptions are injected into the system prompt
    # so the model knows what skills exist.  The full body is only loaded when
    # the model calls load_skill().
    skill_index = await toolbox.list_skills()
    skill_index_text = "\n".join(
        f"- {s['name']}: {s.get('description', '(no description)')}"
        for s in skill_index
    )

    instructions = f"""You are the balanced support resolution agent for enterprise support tickets.
You handle triage, resolution planning, and response drafting with a balance
of cost efficiency and response quality.

## Available governance skills
{skill_index_text}

When handling a ticket, call load_skill() to load any skill whose guidance is
relevant to your current task.  Apply the skill instructions before responding.
"""

    client = FoundryChatClient(
        project_endpoint=project_endpoint,
        model=model,
        credential=credential,
    )

    agent = Agent(
        client=client,
        name="hosted-balanced",
        instructions=instructions,
        tools=[toolbox.load_skill],   # exposes load_skill as a callable tool
    )

    server = ResponsesHostServer(agent)
    await server.run_async()


if __name__ == "__main__":
    asyncio.run(main())
