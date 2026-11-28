# Service level objectives

Measured at **inference-api** (the always-on gateway), so cold starts count against us, as they do for users.

| SLO | SLI | Target | 30-day error budget |
| --- | --- | --- | --- |
| Availability | Share of chat requests that return a non-5xx status | 99.5% | 0.5% of requests (~3.6 h of full outage) |
| Latency | Share of requests whose first token arrives within 2 s | 95% (p95 TTFT ≤ 2 s) | 5% of requests |

## Alerting

Multi-window, multi-burn-rate alerts, as in chapter 5 of the Google SRE Workbook:

| Alert | Long window | Short window | Burn rate | Budget spent before it fires | Severity |
| --- | --- | --- | --- | --- | --- |
| `*FastBurn` | 1 h | 5 m | 14.4× | 2% | page |
| `*SlowBurn` | 6 h | 30 m | 6× | 5% | ticket |

The short window makes an alert resolve quickly once the problem is fixed. The long window keeps one bad
minute from paging anyone.

Rules: [`charts/llm-inference/templates/slo-rules.yaml`](../charts/llm-inference/templates/slo-rules.yaml).
Dashboard: [`charts/llm-inference/dashboards/llm-slo.json`](../charts/llm-inference/dashboards/llm-slo.json).
