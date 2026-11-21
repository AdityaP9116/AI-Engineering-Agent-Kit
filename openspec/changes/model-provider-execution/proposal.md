## Why

Complete the provider integration with reviewable native handoffs and explicitly approved one-shot API calls.

## What Changes

Add a provider argument preview to model recommendations, and add API request preview, execution, receipts and usage capture.

## Capabilities

### New Capabilities

- `model-provider-execution` supports opt-in OpenAI and Anthropic text API requests.

### Modified Capabilities

Model routing reports a concrete native handoff for supported hosts.

## Impact

The default configuration remains offline. Preview does not require provider credentials. Execution requires an opt-in provider, an API-available model and an approval for the exact request.
