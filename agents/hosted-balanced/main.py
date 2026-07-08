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

from azure.identity import DefaultAzureCredential
from agent_framework import Agent
from agent_framework.foundry import FoundryChatClient
from agent_framework_foundry_hosting import ResponsesHostServer

from toolbox_mcp import ToolboxMCPClient


def _credential():
    # In hosted environments, DefaultAzureCredential resolves to managed identity.
    # Locally it falls back to developer credentials.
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

    # Load the governance skill from the toolbox at startup.
    # This keeps skill content out of source code while ensuring it is always applied.
    toolbox = ToolboxMCPClient(
        project_endpoint=project_endpoint,
        toolbox_name=toolbox_name,
        credential=credential,
    )
    await toolbox.connect()
    try:
        skill_markdown = (await toolbox.load_skill("support-governance")).strip()
        if not skill_markdown:
            raise RuntimeError("support-governance skill content was empty.")
        print(
            f"Loaded skill 'support-governance' from toolbox '{toolbox_name}' "
            f"({len(skill_markdown)} chars)."
        )
    except Exception as exc:  # noqa: BLE001
        # Keep the hosted agent available if toolbox skill read is transiently failing.
        print(f"WARNING: toolbox skill load failed, using fallback governance: {exc}")
        skill_markdown = """
# Fallback Governance (toolbox unavailable)
1. If severity is high or critical, include escalation_path.
2. If customer-visible impact is likely, include a mitigation recommendation.
3. Keep risk_summary under 240 characters.
4. Always return strict JSON only (no prose).
"""

    instructions = f"""You are the balanced support resolution agent for enterprise support tickets.
You handle triage, resolution planning, and response drafting with a balance
of cost efficiency and response quality.

## Governance skill loaded from toolbox
Apply the following skill guidance to every response:

{skill_markdown}

## Output contract (strict)
Return ONLY one JSON object with these keys:
- classification (string)
- severity (string)
- recommended_action (string)
- policy_flags (array of strings)
- confidence (number between 0 and 1)
- escalation_path (string)
- risk_summary (string)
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
        default_options={
            "store": False,
            "response_format": {"type": "json_object"},
        },
    )

    server = ResponsesHostServer(agent)
    await server.run_async()


if __name__ == "__main__":
    asyncio.run(main())
