import json
import os
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _strip_wrapping_quotes(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and ((value[0] == value[-1] == '"') or (value[0] == value[-1] == "'")):
        return value[1:-1]
    return value


def _parse_env_lines(text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key:
            continue
        values[key] = _strip_wrapping_quotes(value)
    return values


def _load_env_file(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    return _parse_env_lines(path.read_text(encoding="utf-8"))


def _default_azd_environment() -> str | None:
    if os.environ.get("AZURE_ENV_NAME"):
        return os.environ["AZURE_ENV_NAME"]

    config_path = ROOT / ".azure" / "config.json"
    if not config_path.exists():
        return None

    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None

    if isinstance(config.get("defaultEnvironment"), str) and config["defaultEnvironment"]:
        return config["defaultEnvironment"]

    defaults = config.get("defaults")
    if isinstance(defaults, dict) and isinstance(defaults.get("environment"), str):
        env_name = defaults["environment"]
        if env_name:
            return env_name

    return None


def _env_file_values() -> dict[str, str]:
    values: dict[str, str] = {}
    values.update(_load_env_file(ROOT / ".env"))

    env_name = _default_azd_environment()
    if env_name:
        values.update(_load_env_file(ROOT / ".azure" / env_name / ".env"))

    return values


def _azd_values() -> dict[str, str]:
    try:
        result = subprocess.run(
            ["azd", "env", "get-values"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            check=True,
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        return {}

    return _parse_env_lines(result.stdout)


def resolve_value(*names: str, default: str | None = None) -> str:
    for name in names:
        value = os.environ.get(name)
        if value:
            return value

    file_values = _env_file_values()
    for name in names:
        value = file_values.get(name)
        if value:
            return value

    azd_values = _azd_values()
    for name in names:
        value = azd_values.get(name)
        if value:
            return value

    if default is not None:
        return default

    expected = ", ".join(names)
    raise ValueError(
        f"Missing required setting ({expected}). "
        "Looked in process environment, .env, and .azure/<env>/.env."
    )


def resolve_project_endpoint() -> str:
    return resolve_value("FOUNDRY_PROJECT_ENDPOINT", "AZURE_AI_PROJECT_ENDPOINT")
