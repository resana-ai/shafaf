# Shafaf · AI agents

[Introduction](index.md) · [Features](features.md) · **AI agents** · [Interfaces](interfaces.md) · [Deployment](deployment.md) · [فارسی](../fa/agents.md)

Compare two offers for the same role and city. Enter a consistent pay period, separate fixed compensation from variable benefits and inspect how much evidence supports the local market estimate.

<p align="center"><img src="../figures/ai.svg" alt="Request, assistant and review" width="496"></p>

## Try this request

> Check the monthly pay data available for a support specialist. Identify the location, period, currency and sample limits. If the sample is too small, tell me what is missing.

Open Copilot and check the active account, product and workspace. Choose a record you can inspect yourself. If several records match, identify the intended one before continuing.

![Shafaf](../../images/assistant-guide.png)

## Look up role compensation

```mermaid
sequenceDiagram
    actor Person
    participant Run as Workflow
    participant P0 as Shafaf
    Person->>Run: shafaf_salary
    Note over Person,Run: Check account, permissions and inputs
    Run->>P0: get_salary_benchmark
    P0-->>Run: Result or request for review
    Run-->>Person: Inspect the record and any outstanding decision
```

The diagram follows the published workflow definition. A free-form model request can choose a different route. Read the inputs and tool order below before starting.

Check the units before comparing two amounts. If the source or applicable period is missing, leave the estimate unresolved. Keep anonymous submissions free of identifying detail.

Choose the same city, seniority and pay period on both sides. If the sample is too small, record that uncertainty. Compare the offer’s fixed and variable amounts separately.

## Registered workflows

### Check salary data and verification options

`offer_checks` · `resana.hire_copilot` · Tool sequence

**Inputs** `job`

1. `shafaf.get_salary_benchmark`
2. `tik.list_verification_packages`

### Look up role compensation

`shafaf_salary` · `resana.hire_copilot` · Tool sequence

**Inputs** `job`

1. `shafaf.get_salary_benchmark`

### Compare an offer with the market

`offer_review` · `resana.talent_copilot` · Tool sequence

**Inputs** `job`

1. `separ.list_my_cases`
2. `shafaf.get_salary_benchmark`

## Access and effects

<p align="center"><img src="../figures/access.svg" alt="Consent, scopes and restrictions" width="496"></p>

The list below describes registered tools. Product installation, consent, delegated scopes and the current role determine what a particular assistant can use. Direct product access and assistant access are checked separately.

`critical` × 17 · `outward` × 10 · `read` × 47 · `write` × 6

For a proposed change, compare the destination, contents, subject and effect with the source. Decline a stale proposal. After approval, open the resulting record in the product. For external actions, check the separate delivery or acceptance receipt.

[Interface and permission inventory](interfaces.md)

## Connect a model in Core

Configure inference on the Core service. Supply the credential through the server's secret manager. Keep it out of the browser, repository, image and logs. Free routes depend on provider capacity and the models currently in its catalogue.

```dotenv
CORE_AI_FREE_MODELS_ONLY=true
CORE_AI_OPENROUTER_DATA_COLLECTION=deny
CORE_AI_TRACE_CONTENT=false
```

For OpenRouter, provide `CORE_AI_OPENROUTER_API_KEY` on the server. Use a synthetic record and inspect the selected route, usage, cost, result and run identifier. A guided workflow may complete entirely through tools. Look for the actual inference receipt to confirm a model call.

## When a run stops

| Symptom | Next check |
| --- | --- |
| Tool unavailable | Check installation, account, scope and consent in that order. |
| Waiting for a decision | Inspect the revision, the eligible reviewer and required votes. |
| Incomplete model response | Keep the original draft. Inspect the finish reason and route capacity. |
| Unknown outcome after retry | Read the run history and target record before submitting another change. |

Inspect ingestion timestamps and the analytics worker if a benchmark is stale. Check the market sample and required coverage before increasing worker replicas. A suppressed small sample should remain suppressed.

[Introduction](index.md) · [Features](features.md) · **AI agents** · [Interfaces](interfaces.md) · [Deployment](deployment.md)
