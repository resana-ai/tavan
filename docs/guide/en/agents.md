# Tavan · AI agents

[Introduction](index.md) · [Features](features.md) · **AI agents** · [Interfaces](interfaces.md) · [Deployment](deployment.md) · [فارسی](../fa/agents.md)

Build a short assessment from a job brief. Inspect every question, time allowance and scoring rule in the candidate view. Follow an attempt into the human review queue before comparing results.

<p align="center"><img src="../figures/ai.svg" alt="Request, assistant and review" width="496"></p>

## Try this request

> Review the assessments I can access in Tavan. List the skills they cover and highlight any scoring rule that needs an expert review. Leave drafts unpublished.

Open Copilot and check the active account, product and workspace. Choose a record you can inspect yourself. If several records match, identify the intended one before continuing.

![Tavan](../../images/assistant-guide.png)

## Find available assessments

```mermaid
sequenceDiagram
    actor Person
    participant Run as Workflow
    participant P0 as Tavan
    Person->>Run: tavan_library
    Note over Person,Run: Check account, permissions and inputs
    Run->>P0: list_assessments
    P0-->>Run: Result or request for review
    Run-->>Person: Inspect the record and any outstanding decision
```

The diagram follows the published workflow definition. A free-form model request can choose a different route. Read the inputs and tool order below before starting.

Confirm that reviewers assessed the same question versions and pass mark as the test. Until that evidence exists, keep the item in review. An AI suggestion cannot certify a question.

Review the exact item revision and its initial pass mark with a subject expert. After changing an item, confirm which attempts still use the earlier version. Record the reason for a threshold change.

## Registered workflows

### Check availability and assessment kits

`interview_kit` · `resana.hire_copilot` · Tool sequence

**Inputs** —

1. `vaght.list_bookings`
2. `sohbat.list_interviews`
3. `tavan.list_assessments`

### Find available assessments

`tavan_library` · `resana.hire_copilot` · Tool sequence

**Inputs** —

1. `tavan.list_assessments`

## Access and effects

<p align="center"><img src="../figures/access.svg" alt="Consent, scopes and restrictions" width="496"></p>

The list below describes registered tools. Product installation, consent, delegated scopes and the current role determine what a particular assistant can use. Direct product access and assistant access are checked separately.

`critical` × 21 · `outward` × 12 · `read` × 37 · `write` × 11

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

Monitor grading lag separately from the player. Check one saved attempt through submission and scoring. Keep code execution isolated, with a bounded queue and reviewed network policy. A successful grade cannot replace an expert’s review of the question.

[Introduction](index.md) · [Features](features.md) · **AI agents** · [Interfaces](interfaces.md) · [Deployment](deployment.md)
