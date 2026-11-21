---
name: aek-numerical-correctness
description: Use for numerical algorithms, accelerators or scientific computation.
---

# Numerical correctness

## Trigger

Use for numerical algorithms, accelerators or scientific computation.

## Inputs

Reference implementation, supported inputs, dtype and tolerance rationale.

## Procedure

Compare representative and boundary inputs to a trusted reference. Track absolute and relative error, NaN behavior and precision changes.

## Output

Reproducible reference comparison with defensible tolerances.

## Verification

Exercise exceptional inputs and highest-risk accumulation or precision paths.

## On error

Identify the first divergent operation before another attempt.

## Resources and permissions

Use fixtures and synthetic data where useful. Protect private scientific inputs.
