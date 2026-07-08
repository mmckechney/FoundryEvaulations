import argparse
import json
import time
from pathlib import Path
from typing import Any, Callable, TypeVar

import httpx
from azure.core.exceptions import HttpResponseError
from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient
from env_config import resolve_project_endpoint, resolve_value
from openai import APIConnectionError, APIStatusError, APITimeoutError


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run Foundry cloud eval for workflow outputs.")
    parser.add_argument(
        "--profiles",
        nargs="+",
        default=["cost", "quality"],
        choices=["cost", "balanced", "quality"],
        help="Profiles to evaluate.",
    )
    parser.add_argument(
        "--judge-model",
        default=resolve_value("JUDGE_MODEL_DEPLOYMENT", default="router-balanced"),
        help="Judge model deployment used by evaluators.",
    )
    return parser.parse_args()


def to_dict(value: Any) -> Any:
    if value is None:
        return None
    if hasattr(value, "model_dump"):
        return value.model_dump()
    if isinstance(value, dict):
        return {k: to_dict(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_dict(v) for v in value]
    return value


def compute_pass_rates(output_items: list[dict[str, Any]]) -> dict[str, float]:
    counts: dict[str, dict[str, int]] = {}
    for item in output_items:
        criterion = item.get("name")
        if not criterion:
            continue
        bucket = counts.setdefault(criterion, {"total": 0, "passed": 0})
        bucket["total"] += 1
        passed_flag = item.get("passed")
        label = item.get("label")
        if passed_flag is True or label == "pass":
            bucket["passed"] += 1
    rates: dict[str, float] = {}
    for criterion, bucket in counts.items():
        rates[criterion] = (bucket["passed"] / bucket["total"]) if bucket["total"] else 0.0
    return rates


T = TypeVar("T")
RETRYABLE_STATUS_CODES = {408, 409, 429, 500, 502, 503, 504}


def run_with_retry(
    label: str,
    operation: Callable[[], T],
    retries: int = 6,
    base_delay_seconds: float = 2.0,
) -> T:
    for attempt in range(1, retries + 1):
        try:
            return operation()
        except APIStatusError as exc:
            status_code = getattr(exc, "status_code", None)
            if status_code not in RETRYABLE_STATUS_CODES or attempt == retries:
                raise
        except HttpResponseError as exc:
            status_code = getattr(exc, "status_code", None)
            if status_code is None:
                response = getattr(exc, "response", None)
                status_code = getattr(response, "status_code", None)
            if status_code is not None and status_code not in RETRYABLE_STATUS_CODES:
                raise
            if attempt == retries:
                raise
        except (APIConnectionError, APITimeoutError, httpx.HTTPError):
            if attempt == retries:
                raise

        delay_seconds = min(30.0, base_delay_seconds * (2 ** (attempt - 1)))
        print(
            f"{label} failed on attempt {attempt}/{retries}. "
            f"Retrying in {delay_seconds:.1f}s..."
        )
        time.sleep(delay_seconds)

    raise RuntimeError(f"{label} failed after {retries} retry attempts.")


def upload_eval_input(
    project_client: AIProjectClient,
    openai_client: Any,
    profile: str,
    input_path: Path,
) -> tuple[str, str]:
    """
    Upload eval input and return (source_id, source_type).

    Preferred path is Project Datasets API. If that fails (for example, transient
    project dataset backend errors), fall back to OpenAI Files API.
    """
    dataset_name = f"workflow-{profile}-dataset"

    try:
        dataset = run_with_retry(
            f"{profile}: dataset upload",
            lambda: project_client.datasets.upload_file(
                name=dataset_name,
                version=str(int(time.time())),
                file_path=str(input_path),
            ),
            retries=4,
        )
        return dataset.id, "project_dataset"
    except Exception as exc:
        print(
            f"{profile}: dataset upload via Project Datasets failed "
            f"({type(exc).__name__}: {exc}). "
            "Falling back to OpenAI Files API upload..."
        )

    def upload_file_operation() -> Any:
        with input_path.open("rb") as f:
            return openai_client.files.create(file=f, purpose="evals")

    uploaded_file = run_with_retry(
        f"{profile}: eval file upload",
        upload_file_operation,
        retries=6,
    )
    return uploaded_file.id, "openai_file"


def main() -> None:
    args = parse_args()
    endpoint = resolve_project_endpoint()

    artifacts_dir = Path("artifacts")
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    consolidated: dict[str, Any] = {"judge_model": args.judge_model, "profiles": {}}

    with (
        DefaultAzureCredential() as credential,
        AIProjectClient(endpoint=endpoint, credential=credential, allow_preview=True) as project_client,
        project_client.get_openai_client() as openai_client,
    ):
        for profile in args.profiles:
            input_path = artifacts_dir / f"workflow-{profile}.jsonl"
            if not input_path.exists():
                print(f"Skipping {profile}: {input_path} not found.")
                continue

            input_source_id, input_source_type = upload_eval_input(
                project_client=project_client,
                openai_client=openai_client,
                profile=profile,
                input_path=input_path,
            )

            data_source_config = {
                "type": "custom",
                "item_schema": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "response": {"type": "string"},
                        "context": {"type": "string"},
                    },
                    "required": ["query", "response", "context"],
                },
            }

            testing_criteria = [
                {
                    "type": "azure_ai_evaluator",
                    "name": "coherence",
                    "evaluator_name": "builtin.coherence",
                    "initialization_parameters": {"model": args.judge_model},
                    "data_mapping": {
                        "query": "{{item.query}}",
                        "response": "{{item.response}}",
                    },
                },
                {
                    "type": "azure_ai_evaluator",
                    "name": "relevance",
                    "evaluator_name": "builtin.relevance",
                    "initialization_parameters": {"model": args.judge_model},
                    "data_mapping": {
                        "query": "{{item.query}}",
                        "response": "{{item.response}}",
                    },
                },
                {
                    "type": "azure_ai_evaluator",
                    "name": "groundedness",
                    "evaluator_name": "builtin.groundedness",
                    "initialization_parameters": {"model": args.judge_model},
                    "data_mapping": {
                        "query": "{{item.query}}",
                        "response": "{{item.response}}",
                        "context": "{{item.context}}",
                    },
                },
            ]

            eval_object = run_with_retry(
                f"{profile}: eval create",
                lambda: openai_client.evals.create(
                    name=f"support-workflow-{profile}-eval",
                    data_source_config=data_source_config,
                    testing_criteria=testing_criteria,
                ),
            )

            eval_run = run_with_retry(
                f"{profile}: eval run create",
                lambda: openai_client.evals.runs.create(
                    eval_id=eval_object.id,
                    name=f"support-workflow-{profile}-run",
                    data_source={
                        "type": "jsonl",
                        "source": {
                            "type": "file_id",
                            "id": input_source_id,
                        },
                    },
                ),
            )

            while True:
                run = run_with_retry(
                    f"{profile}: eval run poll",
                    lambda: openai_client.evals.runs.retrieve(
                        run_id=eval_run.id,
                        eval_id=eval_object.id,
                    ),
                    retries=8,
                )
                if run.status in ("completed", "failed", "cancelled"):
                    break
                time.sleep(10)

            output_items = run_with_retry(
                f"{profile}: eval output items",
                lambda: [
                    to_dict(item)
                    for item in openai_client.evals.runs.output_items.list(
                        run_id=run.id,
                        eval_id=eval_object.id,
                    )
                ],
                retries=8,
            )

            profile_summary = {
                "profile": profile,
                "dataset_id": input_source_id,
                "input_source_type": input_source_type,
                "eval_id": eval_object.id,
                "run_id": run.id,
                "status": run.status,
                "report_url": getattr(run, "report_url", None),
                "run_result": to_dict(run),
                "pass_rates": compute_pass_rates(output_items),
                "output_items_count": len(output_items),
            }

            output_path = artifacts_dir / f"eval-{profile}.json"
            output_path.write_text(json.dumps(profile_summary, indent=2), encoding="utf-8")
            consolidated["profiles"][profile] = profile_summary
            print(f"Wrote evaluation summary: {output_path}")

    consolidated_path = artifacts_dir / "eval-summary.json"
    consolidated_path.write_text(json.dumps(consolidated, indent=2), encoding="utf-8")
    print(f"Wrote consolidated evaluation summary: {consolidated_path}")


if __name__ == "__main__":
    main()
