import argparse
import json
import os
from collections import Counter
from pathlib import Path
from typing import Any

from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run triage -> resolver -> reviewer workflow.")
    parser.add_argument("--profile", choices=["cost", "balanced", "quality"], required=True)
    parser.add_argument("--input", type=Path, required=True, help="Input synthetic dataset JSONL.")
    parser.add_argument("--output", type=Path, required=True, help="Workflow output JSONL path.")
    parser.add_argument("--limit", type=int, default=0, help="Optional max rows to process (0 = all).")
    return parser.parse_args()


def get_env(*names: str) -> str:
    for name in names:
        value = os.environ.get(name)
        if value:
            return value
    raise ValueError(f"Missing environment variable. Expected one of: {', '.join(names)}")


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def usage_dict(response: Any) -> dict[str, int]:
    usage = getattr(response, "usage", None)
    if usage is None:
        return {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
    return {
        "input_tokens": int(getattr(usage, "input_tokens", 0) or 0),
        "output_tokens": int(getattr(usage, "output_tokens", 0) or 0),
        "total_tokens": int(getattr(usage, "total_tokens", 0) or 0),
    }


def invoke_agent(openai_client: Any, agent_name: str, prompt: str) -> tuple[str, dict[str, int], str]:
    response = openai_client.responses.create(
        input=prompt,
        extra_body={"agent_reference": {"name": agent_name, "type": "agent_reference"}},
    )
    model_name = str(getattr(response, "model", "unknown"))
    return response.output_text, usage_dict(response), model_name


def main() -> None:
    args = parse_args()
    endpoint = get_env("FOUNDRY_PROJECT_ENDPOINT", "AZURE_AI_PROJECT_ENDPOINT")

    records = load_jsonl(args.input)
    if args.limit > 0:
        records = records[: args.limit]

    args.output.parent.mkdir(parents=True, exist_ok=True)
    summary_path = Path("artifacts") / f"workflow-summary-{args.profile}.json"
    summary_path.parent.mkdir(parents=True, exist_ok=True)

    model_counter: Counter[str] = Counter()
    total_tokens = 0
    total_rows = 0

    with (
        DefaultAzureCredential() as credential,
        AIProjectClient(endpoint=endpoint, credential=credential, allow_preview=True) as project_client,
        project_client.get_openai_client() as openai_client,
    ):
        with args.output.open("w", encoding="utf-8") as out:
            for item in records:
                query = item.get("customer_message") or item.get("issue_summary") or json.dumps(item)

                triage_prompt = (
                    "Classify and assess this enterprise support ticket. "
                    "Return concise structured JSON only.\n\n"
                    f"Ticket:\n{json.dumps(item, ensure_ascii=True)}"
                )
                triage_text, triage_usage, triage_model = invoke_agent(
                    openai_client, f"triage-{args.profile}", triage_prompt
                )

                resolver_prompt = (
                    "Create a practical resolution plan and customer-facing response using this ticket and triage result.\n\n"
                    f"Ticket:\n{json.dumps(item, ensure_ascii=True)}\n\n"
                    f"Triage result:\n{triage_text}"
                )
                resolver_text, resolver_usage, resolver_model = invoke_agent(
                    openai_client, f"resolver-{args.profile}", resolver_prompt
                )

                reviewer_prompt = (
                    "Review this proposed response for policy compliance, correctness, and clarity. "
                    "Return the final response to send to the customer.\n\n"
                    f"Ticket:\n{json.dumps(item, ensure_ascii=True)}\n\n"
                    f"Resolver draft:\n{resolver_text}"
                )
                reviewer_text, reviewer_usage, reviewer_model = invoke_agent(
                    openai_client, f"reviewer-{args.profile}", reviewer_prompt
                )

                triage_total = triage_usage["total_tokens"]
                resolver_total = resolver_usage["total_tokens"]
                reviewer_total = reviewer_usage["total_tokens"]
                workflow_total = triage_total + resolver_total + reviewer_total

                model_counter.update([triage_model, resolver_model, reviewer_model])
                total_tokens += workflow_total
                total_rows += 1

                output_row = {
                    "ticket_id": item.get("ticket_id") or item.get("_seed", {}).get("id"),
                    "profile": args.profile,
                    "query": query,
                    "response": reviewer_text,
                    "context": json.dumps(
                        {
                            "ticket": item,
                            "triage_output": triage_text,
                            "resolver_output": resolver_text,
                        },
                        ensure_ascii=True,
                    ),
                    "ground_truth": item.get("expected_resolution_category", ""),
                    "triage_output": triage_text,
                    "resolver_output": resolver_text,
                    "reviewer_output": reviewer_text,
                    "token_usage": {
                        "triage": triage_usage,
                        "resolver": resolver_usage,
                        "reviewer": reviewer_usage,
                        "total_tokens": workflow_total,
                    },
                    "selected_models": {
                        "triage": triage_model,
                        "resolver": resolver_model,
                        "reviewer": reviewer_model,
                    },
                }
                out.write(json.dumps(output_row, ensure_ascii=True) + "\n")

    summary = {
        "profile": args.profile,
        "rows": total_rows,
        "avg_total_tokens_per_ticket": (total_tokens / total_rows) if total_rows else 0,
        "total_tokens": total_tokens,
        "selected_model_counts": dict(model_counter),
        "output_file": str(args.output),
    }
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print(f"Wrote workflow output: {args.output}")
    print(f"Wrote workflow summary: {summary_path}")


if __name__ == "__main__":
    main()
