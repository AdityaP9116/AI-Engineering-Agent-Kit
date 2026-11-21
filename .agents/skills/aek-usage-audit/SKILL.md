---
name: aek-usage-audit
description: Use when reviewing available model and tool usage metadata.
---

# Usage audit

## Trigger

Use when reviewing available model and tool usage metadata.

## Inputs

Observed host or provider usage with provenance.

## Procedure

Record supported counters using aek usage record. Leave absent metrics null. Compare aek usage report and context evaluation output.

## Output

Observed counters and coverage counts.

## Verification

Verify provider provenance and avoid double counting events.

## On error

Mark absent data unknown and report measurement coverage.

## Resources and permissions

Exclude secrets and raw payloads. Token counts do not quantify subscription quota consumption.
