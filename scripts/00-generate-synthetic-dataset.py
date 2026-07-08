import argparse
import json
import os
import random
from pathlib import Path

from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from openai import AzureOpenAI


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate synthetic support ticket dataset.")
    parser.add_argument("--count", type=int, default=60, help="Number of records to generate.")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/synthetic-support.jsonl"),
        help="Output JSONL path.",
    )
    return parser.parse_args()


def create_client() -> AzureOpenAI:
    endpoint = os.environ.get("FOUNDRY_PROJECT_ENDPOINT") or os.environ.get("AZURE_AI_PROJECT_ENDPOINT")
    if not endpoint:
        raise ValueError("FOUNDRY_PROJECT_ENDPOINT or AZURE_AI_PROJECT_ENDPOINT is required.")

    token_provider = get_bearer_token_provider(
        DefaultAzureCredential(), "https://cognitiveservices.azure.com/.default"
    )

    return AzureOpenAI(
        azure_endpoint=endpoint,
        azure_ad_token_provider=token_provider,
        api_version="2025-01-01-preview",
    )


def extract_json(text: str) -> dict:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.removeprefix("```json").removeprefix("```").strip()
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3].strip()
    return json.loads(cleaned)


def generate_record(client: AzureOpenAI, model: str, idx: int) -> dict:
    categories = ["billing", "technical", "security", "licensing"]
    severities = ["low", "medium", "high", "critical"]
    products = ["Contoso CRM", "Contoso Data Lake", "Contoso Identity Hub"]

    seed = {
        "id": f"TKT-{idx:05d}",
        "category": random.choice(categories),
        "severity": random.choice(severities),
        "product": random.choice(products),
        "enterprise_context": random.choice(
            [
                "global rollout in 12 countries",
                "regulated financial workload",
                "healthcare data residency constraints",
                "manufacturing IoT with 24x7 SLA",
            ]
        ),
    }

    prompt = f"""
You are generating synthetic enterprise support tickets for evaluating a multi-agent support workflow.
Return exactly one JSON object. No markdown.

Fields required:
- ticket_id
- customer_tier
- category
- severity
- product
- issue_summary
- customer_message
- expected_resolution_category
- expected_priority

Use this seed as hard constraints:
{json.dumps(seed)}
"""

    response = client.responses.create(
        model=model,
        input=prompt,
        max_output_tokens=500,
        temperature=0.8,
    )

    record = extract_json(response.output_text)
    record["_seed"] = seed
    return record


def main() -> None:
    args = parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)

    model = os.environ.get("JUDGE_MODEL_DEPLOYMENT", "gpt41mini-judge")
    client = create_client()

    with args.output.open("w", encoding="utf-8") as f:
        for i in range(1, args.count + 1):
            record = generate_record(client, model, i)
            f.write(json.dumps(record, ensure_ascii=True) + "\n")

    print(f"Wrote {args.count} records to {args.output}")


if __name__ == "__main__":
    main()
