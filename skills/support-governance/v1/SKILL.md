---
name: support-governance
description: Enterprise support response governance for triage, resolver, and reviewer agents.
version: v1
---

# Objective

Apply enterprise policy checks to support-ticket handling in a consistent way across all agents.

# Required Behaviors

1. Do not invent product capabilities or unsupported workarounds.
2. Cite the policy category used for each decision:
   - Security
   - Compliance
   - Reliability
   - Cost
3. If uncertain, explicitly mark assumptions and request missing information.
4. Prefer concise, auditable explanations over verbose answers.

# Output Contract

Always emit JSON with this exact shape:

```json
{
  "classification": "billing|technical|security|other",
  "severity": "low|medium|high|critical",
  "recommended_action": "string",
  "policy_flags": ["string"],
  "confidence": 0.0
}
```
