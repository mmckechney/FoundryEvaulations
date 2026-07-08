import io
import os
import zipfile
from pathlib import Path

from azure.core.exceptions import ResourceNotFoundError
from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient
from azure.ai.projects.models import (
    CreateSkillVersionFromFilesBody,
    ToolboxSearchPreviewToolboxTool,
    ToolboxSkillReference,
)


SKILL_NAME = "support-governance"
TOOLBOX_NAME = "support-toolbox"


def get_env(*names: str) -> str:
    for name in names:
        value = os.environ.get(name)
        if value:
            return value
    raise ValueError(f"Missing environment variable. Expected one of: {', '.join(names)}")


def zip_skill_folder(skill_folder: Path) -> tuple[str, bytes]:
    if not (skill_folder / "SKILL.md").exists():
        raise FileNotFoundError(f"SKILL.md not found in {skill_folder}")

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for file in skill_folder.rglob("*"):
            if file.is_file():
                archive.write(file, file.relative_to(skill_folder))

    return f"{skill_folder.name}.zip", buffer.getvalue()


def main() -> None:
    endpoint = get_env("FOUNDRY_PROJECT_ENDPOINT", "AZURE_AI_PROJECT_ENDPOINT")
    root = Path(__file__).resolve().parents[1]
    v1_dir = root / "skills" / "support-governance" / "v1"
    v2_dir = root / "skills" / "support-governance" / "v2"

    v1_name, v1_zip = zip_skill_folder(v1_dir)
    v2_name, v2_zip = zip_skill_folder(v2_dir)

    with (
        DefaultAzureCredential() as credential,
        AIProjectClient(endpoint=endpoint, credential=credential, allow_preview=True) as project_client,
    ):
        try:
            project_client.beta.skills.delete(SKILL_NAME)
        except ResourceNotFoundError:
            pass

        created_v1 = project_client.beta.skills.create_from_files(
            SKILL_NAME,
            content=CreateSkillVersionFromFilesBody(files=[(v1_name, v1_zip, "application/zip")]),
        )
        print(f"Created {created_v1.name} version {created_v1.version} from v1.")

        created_v2 = project_client.beta.skills.create_from_files(
            SKILL_NAME,
            content=CreateSkillVersionFromFilesBody(files=[(v2_name, v2_zip, "application/zip")]),
        )
        print(f"Created {created_v2.name} version {created_v2.version} from v2.")

        updated_skill = project_client.beta.skills.update(
            SKILL_NAME,
            default_version=created_v2.version,
        )
        print(f"Updated default skill version to {updated_skill.default_version}.")

        toolbox_version = project_client.toolboxes.create_version(
            name=TOOLBOX_NAME,
            description="Shared support governance toolbox with attached skill.",
            tools=[ToolboxSearchPreviewToolboxTool()],
            skills=[ToolboxSkillReference(name=SKILL_NAME, version=created_v2.version)],
        )
        project_client.toolboxes.update(TOOLBOX_NAME, default_version=toolbox_version.version)
        print(f"Published toolbox {TOOLBOX_NAME} version {toolbox_version.version}.")


if __name__ == "__main__":
    main()
