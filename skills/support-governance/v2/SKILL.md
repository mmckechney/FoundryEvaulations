---
name: support-governance
description: Enterprise support response governance with stronger safety and escalation policy.
version: v2
---

# Objective

Standardize support-ticket decisions across triage, resolver, and reviewer agents with explicit escalation guardrails.

# Required Behaviors

1. Follow all v1 constraints.
2. If severity is `high` or `critical`, include an `escalation_path`.
3. If customer-visible impact is likely, include rollback or mitigation recommendation.
4. Add a `risk_summary` capped at 240 characters.

# Output Contract

Always emit JSON with this exact shape:

```json
{
  "classification": "billing|technical|security|other",
  "severity": "low|medium|high|critical",
  "recommended_action": "string",
  "policy_flags": ["string"],
  "confidence": 0.0,
  "escalation_path": "string|null",
  "risk_summary": "string"
}
```
