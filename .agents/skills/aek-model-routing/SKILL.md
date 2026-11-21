---
name: aek-model-routing
description: Use when estimated complexity or required capabilities justify a model choice.
---

# Model routing

## Trigger

Use when estimated complexity or required capabilities justify a model choice.

## Inputs

Task profile, available host and model registry.

## Procedure

Run aek models recommend with task metadata. Assess the current model and supported settings. Offer the native handoff if the user wants to switch.

## Output

A capability, reasoning and fallback recommendation.

## Verification

Check model ID, tools, billing and availability in the native host.

## On error

Continue in the current session if registration, availability or approval is unavailable.

## Resources and permissions

Native handoff arguments are a preview. For a separately configured paid API request, use api-preview and get approval for the exact prompt and limits before api-run.

Use environments route to choose an eligible execution host. Select the model separately inside that host.
