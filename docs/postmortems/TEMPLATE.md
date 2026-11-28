# Postmortem: drill {{DRILL}} ({{DATE}})

**Type:** planned failure drill, blameless format. Timings below are filled in by `scripts/run-drill.sh`;
complete the other sections after reviewing the dashboard.

## Summary

_One or two sentences: what broke, what users saw, how it was detected and recovered._

## Hypothesis

{{HYPOTHESIS}}

**Result:** Litmus verdict `{{VERDICT}}`. Hypothesis confirmed? _yes / no, and why_

## Timeline (UTC)

| Time | Event |
| --- | --- |
| {{T0}} | Fault injected |
| +{{TTD}} | Detected by `{{ALERT}}` |
| +{{TTR}} | SLIs back within SLO (error ratio < 0.5%, slow-TTFT ratio < 5%) |

## Impact

| Metric | Value |
| --- | --- |
| Peak 5m error ratio | {{PEAK_ERR}} |
| Peak p95 time to first token (s) | {{PEAK_TTFT}} |
| Availability error budget remaining after drill | {{BUDGET}} |

## Root cause and contributing factors

_What failed, and why the system behaved the way it did._

## What went well

-

## What went wrong

-

## Action items

| Action | Owner | Status |
| --- | --- | --- |
| | | |
