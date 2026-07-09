# Workflow Model Cost Breakdown

Computed from token usage in:
- `artifacts\workflow-cost.jsonl`
- `artifacts\workflow-balanced.jsonl`
- `artifacts\workflow-quality.jsonl`

## Rates Used (USD per 1M tokens)

| Model | Input | Output |
|---|---:|---:|
| `gpt-oss-120b` | 0.150 | 0.600 |
| `grok-4-1-fast-reasoning` | 0.200 | 0.500 |
| `gpt-5-2025-08-07` | 1.25 | 10.00 |
| `gpt-5.4-2026-03-05` | 2.50 | 15.00 |
| `gpt-5.5-2026-04-24` | 5.00 | 30.00 |

## Per-Model Cost by File

| File | Model | Input tokens | Output tokens | Cost (USD) |
|---|---|---:|---:|---:|
| `workflow-balanced.jsonl` | `gpt-5-2025-08-07` | 7,607 | 48,807 | 0.497579 |
| `workflow-balanced.jsonl` | `gpt-5.4-2026-03-05` | 30,029 | 68,692 | 1.105453 |
| `workflow-balanced.jsonl` | `grok-4-1-fast-reasoning` | 78,858 | 152,026 | 0.091785 |
| `workflow-cost.jsonl` | `gpt-oss-120b` | 98,625 | 82,153 | 0.064086 |
| `workflow-cost.jsonl` | `grok-4-1-fast-reasoning` | 22,308 | 40,515 | 0.024719 |
| `workflow-quality.jsonl` | `gpt-5.4-2026-03-05` | 6,484 | 10,823 | 0.178555 |
| `workflow-quality.jsonl` | `gpt-5.5-2026-04-24` | 124,386 | 121,484 | 4.266450 |

## Cumulative Total Cost per File

| File | Cumulative total cost across models (USD) |
|---|---:|
| `workflow-balanced.jsonl` | **1.694816** |
| `workflow-cost.jsonl` | **0.088805** |
| `workflow-quality.jsonl` | **4.445005** |
