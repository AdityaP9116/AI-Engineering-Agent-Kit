---
name: aek-benchmark-kernel
description: Use when assessing a kernel performance change.
---

# Benchmark kernel

## Trigger

Use when assessing a kernel performance change.

## Inputs

Reference, tolerances, devices, workload and measurement procedure.

## Procedure

Verify numerical results first. Fix dimensions, dtype, device, compiler, warmup and synchronization, then compare paired measurements with a baseline.

## Output

Correctness evidence and benchmark measurements with environment metadata.

## Verification

Run repeated trials and report distribution and regression thresholds.

## On error

Retain failing dimensions and avoid reporting speedups on invalid outputs.

## Resources and permissions

Use safe bounded workloads on authorized hardware.
