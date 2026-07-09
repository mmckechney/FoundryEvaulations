# Cost vs Quality Evaluation Summary

This report combines workflow token-cost calculations from `artifacts\workflow-*.jsonl` with Foundry evaluation outcomes from `artifacts\eval-*.json`.

All three router profiles (`cost`, `balanced`, `quality`) evaluated across 60 enterprise support tickets using Foundry's built-in `coherence`, `relevance`, and `groundedness` evaluators with `router-balanced` as the judge model.

## Method

- **Cost basis:** published per-1M-token model rates applied to actual `input_tokens` and `output_tokens` recorded in each workflow artifact.
- **Relative cost:** `profile total cost / cost-profile total cost` (1.00x = cheapest baseline).
- **Quality index:** arithmetic mean of the three evaluator pass rates (coherence, relevance, groundedness).
- **Quality per $:** `quality index / cost per ticket` — higher means more quality delivered per dollar spent.

### Model Rates Used (USD per 1M tokens)

| Model | Input | Output |
|---|---:|---:|
| `gpt-oss-120b` | 0.150 | 0.600 |
| `grok-4-1-fast-reasoning` | 0.200 | 0.500 |
| `gpt-5-2025-08-07` | 1.25 | 10.00 |
| `gpt-5.4-2026-03-05` | 2.50 | 15.00 |
| `gpt-5.5-2026-04-24` | 5.00 | 30.00 |

## Combined Results

| Profile | Tickets | Total cost (USD) | Cost per ticket (USD) | Relative cost | Coherence | Relevance | Groundedness | Quality index | Quality per $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `cost` | 60 | 0.088805 | 0.001480 | 1.00x | 100.00% | 100.00% | 88.33% | 96.11% | 649.35 |
| `balanced` | 60 | 1.694816 | 0.028247 | 19.08x | 100.00% | 98.33% | 95.00% | 97.78% | 34.62 |
| `quality` | 60 | 4.445005 | 0.074083 | 50.05x | 100.00% | 100.00% | 100.00% | 100.00% | 13.50 |

## Models Used per Profile

| Profile | Model | Invocations | Input tokens | Output tokens |
|---|---|---:|---:|---:|
| `cost` | `gpt-oss-120b` | 144 | 98,625 | 82,153 |
| `cost` | `grok-4-1-fast-reasoning` | 36 | 22,308 | 40,515 |
| `balanced` | `grok-4-1-fast-reasoning` | 135 | 78,858 | 152,026 |
| `balanced` | `gpt-5-2025-08-07` | 9 | 7,607 | 48,807 |
| `balanced` | `gpt-5.4-2026-03-05` | 36 | 30,029 | 68,692 |
| `quality` | `gpt-5.5-2026-04-24` | 170 | 124,386 | 121,484 |
| `quality` | `gpt-5.4-2026-03-05` | 10 | 6,484 | 10,823 |

## Interpretation

- **`cost`** is the cheapest path by far ($0.0015/ticket) and still scores well — 96.1% quality index — but groundedness drops to **88.3%**, meaning 7 of 60 responses were not fully grounded in the provided context. For high-volume, low-risk triage this is a strong default.
- **`balanced`** costs **19x** more per ticket ($0.028) but gains 1.7 points on quality index (97.8%), with groundedness improving to 95%. The router dynamically mixed `grok-4-1-fast-reasoning` for most calls and escalated to `gpt-5.4` for harder tickets. Best value if response quality matters for customer-facing output.
- **`quality`** costs **50x** the baseline ($0.074/ticket) and achieves a perfect 100% pass rate on all three evaluators. The router used `gpt-5.5` for 94% of invocations. Use for high-risk, regulated, or executive-facing tickets where no errors are acceptable.
- **Quality per $** tells the most useful tradeoff story: `cost` delivers 649 quality units per dollar, `balanced` 35, and `quality` only 13.5. The dramatic drop from `cost` to `balanced` reflects the premium paid for richer models; the additional drop from `balanced` to `quality` is even steeper for a much smaller quality gain.

## Foundry Evaluation Reports

- [`cost` eval run](https://ai.azure.com/nextgen/r/DZATJdZDTbeukFi044NGKQ,rg-mmckechney-special-goggles,,aifoundryc7egvofuklhgs,proj-multiagent-demo/build/evaluations/eval_1b3b0e46d00b401d9e3fb88fa937c02a/run/evalrun_67e1840b78ca4a4fb6e80845016d6dba)
- [`balanced` eval run](https://ai.azure.com/nextgen/r/DZATJdZDTbeukFi044NGKQ,rg-mmckechney-special-goggles,,aifoundryc7egvofuklhgs,proj-multiagent-demo/build/evaluations/eval_6ffdee8b16624e5d9cde8e741939f294/run/evalrun_ee59dc778b6f4ab9a4559454fd64e355)
- [`quality` eval run](https://ai.azure.com/nextgen/r/DZATJdZDTbeukFi044NGKQ,rg-mmckechney-special-goggles,,aifoundryc7egvofuklhgs,proj-multiagent-demo/build/evaluations/eval_0a839f5e62074df3bd162dbd24e3ade6/run/evalrun_7fe161f1c4494a92b30d3de7d8db857d)
