import io
import os
import zipfile

from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient
from azure.ai.projects.models import PromptAgentDefinition


SKILL_NAME = "support-governance"

PROFILE_MODEL = {
    "cost": "router-cost",
    "balanced": "router-balanced",
    "quality": "router-quality",
}

ROLE_INSTRUCTIONS = {
    "triage": (
        "You are the triage agent for enterprise support tickets. "
        "Classify ticket category and severity, identify key risks, and return a concise structured result."
    ),
    "resolver": (
        "You are the resolver agent for enterprise support tickets. "
        "Propose a practical, policy-compliant resolution plan and draft a customer-facing response."
    ),
    "reviewer": (
        "You are the reviewer agent for enterprise support tickets. "
        "Check the resolver output for correctness, policy compliance, and clarity, then return a final response."
    ),
}


def get_env(*names: str) -> str:
    for name in names:
        value = os.environ.get(name)
        if value:
            return value
    raise ValueError(f"Missing environment variable. Expected one of: {', '.join(names)}")


def read_skill_markdown(project_client: AIProjectClient, skill_name: str) -> str:
    package = b"".join(project_client.beta.skills.download(skill_name))
    with zipfile.ZipFile(io.BytesIO(package), "r") as archive:
        for name in archive.namelist():
            if name.lower().endswith("skill.md"):
                return archive.read(name).decode("utf-8")
    raise FileNotFoundError(f"No SKILL.md found in downloaded package for skill '{skill_name}'.")


def main() -> None:
    endpoint = get_env("FOUNDRY_PROJECT_ENDPOINT", "AZURE_AI_PROJECT_ENDPOINT")

    with (
        DefaultAzureCredential() as credential,
        AIProjectClient(endpoint=endpoint, credential=credential, allow_preview=True) as project_client,
    ):
        skill_md = read_skill_markdown(project_client, SKILL_NAME)

        for profile, model in PROFILE_MODEL.items():
            for role, base_instruction in ROLE_INSTRUCTIONS.items():
                agent_name = f"{role}-{profile}"
                definition = PromptAgentDefinition(
                    model=model,
                    temperature=0.2,
                    instructions=(
                        f"{base_instruction}\n\n"
                        "Apply the following shared governance skill instructions:\n"
                        f"{skill_md}"
                    ),
                )
                agent = project_client.agents.create_version(
                    agent_name=agent_name,
                    definition=definition,
                )
                print(
                    f"Created/updated agent {agent.name} version {agent.version} "
                    f"(model deployment: {model})."
                )


if __name__ == "__main__":
    main()
