# Foundry Multi-Agent Cost vs Quality Demo

This repository contains a fully runnable Azure AI Foundry demo that shows:

1. Cost vs accuracy tradeoffs in a multi-agent workflow
2. Shared Foundry Skills (preview) across agents
3. Synthetic-data-based evaluation
4. Model routing with Foundry model router (`cost`, `balanced`, `quality`)

## 1. Architecture

Three prompt agents process enterprise support tickets:

- `triage-*` (fast classification)
- `resolver-*` (draft response)
- `reviewer-*` (policy and quality check)

Each profile uses a different model router deployment:

- Cost profile -> `router-cost`
- Balanced profile -> `router-balanced`
- Quality profile -> `router-quality`

Shared behavior is provided by a versioned `support-governance` Skill.

## 2. Infrastructure

Infrastructure is deployed with Bicep + azd (`azd up`) and includes:

- Azure AI Foundry account + project
- Storage account
- Key Vault
- Application Insights

### Deploy

```powershell
az login
azd auth login
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r .\requirements.txt
azd up
```

## 3. Model Router Deployments

The post-provision hook runs `scripts\01-deploy-model-router.ps1`, which creates:

- `router-cost`
- `router-balanced`
- `router-quality`

using ARM REST (`Microsoft.CognitiveServices/accounts/deployments@2025-10-01-preview`) and model `model-router` version `2025-11-18`.

By default, synthetic data generation and evaluation use `router-balanced` as the judge model deployment.

## 4. Skills (preview)

Two versions of the same skill are provided:

- `skills\support-governance\v1\SKILL.md`
- `skills\support-governance\v2\SKILL.md`

`scripts\02-register-skills.py`:

- uploads v1 and v2 to Foundry Skills API
- sets the default version to v2
- attaches the skill to `support-toolbox`

## 5. Agent Definitions

`scripts\03-create-agents.py` creates profile-specific prompt agents:

- `triage-cost`, `resolver-cost`, `reviewer-cost`
- `triage-balanced`, `resolver-balanced`, `reviewer-balanced`
- `triage-quality`, `resolver-quality`, `reviewer-quality`

## 6. Synthetic Data

`scripts\00-generate-synthetic-dataset.py` generates synthetic support tickets and writes JSONL:

```powershell
python .\scripts\00-generate-synthetic-dataset.py --count 60 --output .\data\synthetic-support.jsonl
```

## 7. Evaluation Pipeline

Run workflow outputs:

```powershell
python .\scripts\04-run-workflow.py --profile cost --input .\data\synthetic-support.jsonl --output .\artifacts\workflow-cost.jsonl
python .\scripts\04-run-workflow.py --profile quality --input .\data\synthetic-support.jsonl --output .\artifacts\workflow-quality.jsonl
```

Run evaluation:

```powershell
python .\scripts\05-evaluate-profiles.py --judge-model router-balanced
python .\scripts\06-compare-results.py
```

Final comparison report is written to:

- `artifacts\final-comparison.md`

## 8. Demo Walkthrough

1. `azd up` to provision and bootstrap (router + skills + agents)
2. Generate synthetic data
3. Run workflow in cost profile
4. Run workflow in quality profile
5. Evaluate both outputs
6. Present comparison table (`final-comparison.md`)

## 9. Official References

- Model router concepts:  
  `https://learn.microsoft.com/en-us/azure/foundry/openai/concepts/model-router`
- Model router how-to:  
  `https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/model-router`
- Model router with agents:  
  `https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/model-router-agents`
- Skills (preview):  
  `https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/skills`
- A2A tool:  
  `https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/agent-to-agent`
- Built-in evaluators:  
  `https://learn.microsoft.com/en-us/azure/foundry/concepts/built-in-evaluators`
- Cloud evaluation:  
  `https://learn.microsoft.com/en-us/azure/foundry/how-to/develop/cloud-evaluation`
- azd evaluation flow:  
  `https://learn.microsoft.com/en-us/azure/foundry/observability/how-to/azure-developer-cli-evaluation`
- azd starter sample:  
  `https://github.com/Azure-Samples/azd-ai-starter-basic`
- Foundry samples:  
  `https://github.com/microsoft-foundry/foundry-samples`
