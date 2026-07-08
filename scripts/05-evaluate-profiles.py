import argparse
import json
import os
import time
from pathlib import Path
from typing import Any

from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient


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
        default=os.environ.get("JUDGE_MODEL_DEPLOYMENT", "gpt41mini-judge"),
        help="Judge model deployment used by evaluators.",
    )
    return parser.parse_args()


def get_env(*names: str) -> str:
    for name in names:
        value = os.environ.get(name)
        if value:
            return value
    raise ValueError(f"Missing environment variable. Expected one of: {', '.join(names)}")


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


def main() -> None:
    args = parse_args()
    endpoint = get_env("FOUNDRY_PROJECT_ENDPOINT", "AZURE_AI_PROJECT_ENDPOINT")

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

            dataset = project_client.datasets.upload_file(
                name=f"workflow-{profile}-dataset",
                version=str(int(time.time())),
                file_path=str(input_path),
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

            eval_object = openai_client.evals.create(
                name=f"support-workflow-{profile}-eval",
                data_source_config=data_source_config,
                testing_criteria=testing_criteria,
            )

            eval_run = openai_client.evals.runs.create(
                eval_id=eval_object.id,
                name=f"support-workflow-{profile}-run",
                data_source={
                    "type": "jsonl",
                    "source": {
                        "type": "file_id",
                        "id": dataset.id,
                    },
                },
            )

            while True:
                run = openai_client.evals.runs.retrieve(run_id=eval_run.id, eval_id=eval_object.id)
                if run.status in ("completed", "failed", "cancelled"):
                    break
                time.sleep(10)

            output_items = [
                to_dict(item)
                for item in openai_client.evals.runs.output_items.list(
                    run_id=run.id,
                    eval_id=eval_object.id,
                )
            ]

            profile_summary = {
                "profile": profile,
                "dataset_id": dataset.id,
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
