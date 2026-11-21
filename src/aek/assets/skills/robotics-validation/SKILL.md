---
name: aek-robotics-validation
description: Use when changing a robot subsystem or embedded AI integration.
---

# Robotics validation

## Trigger

Use when changing a robot subsystem or embedded AI integration.

## Inputs

Interface contracts, hardware constraints, safety envelope and simulator.

## Procedure

Verify interfaces and fault behavior in simulation. Document safety assumptions and field protocol. Require explicit approval and operator readiness before physical actuation.

## Output

Simulation evidence and separately labeled physical evidence if authorized.

## Verification

Test loss of communication, stale sensor data and safe stop behavior.

## On error

Preserve a safe state and stop testing on unexpected motion or unsafe evidence.

## Resources and permissions

Restrict operations to approved devices and conditions.
