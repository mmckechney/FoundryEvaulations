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

# Allow scripts/env_config to be imported when running locally
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from azure.identity import DefaultAzureCredential, ManagedIdentityCredential
from agent_framework import Agent
from agent_framework.foundry import FoundryChatClient
from agent_framework_foundry_hosting import serve

from toolbox_mcp import ToolboxMCPClient


def _credential():
    if os.environ.get("FOUNDRY_AGENT_RUNTIME"):
        return ManagedIdentityCredential()
    return DefaultAzureCredential()


def _resolve(key: str, default: str | None = None) -> str:
    """Read from process env, fall back to env_config if available locally."""
    value = os.environ.get(key)
    if value:
        return value
    try:
        from env_config import resolve_value
        return resolve_value(key, default=default or "")
    except Exception:
        pass
    if default is not None:
        return default
    raise RuntimeError(f"Required env var '{key}' not set.")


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

    await serve(agent)


if __name__ == "__main__":
    asyncio.run(main())
