# Runbook: LLMLatencyFastBurn / LLMLatencySlowBurn

**Meaning:** more than 5% of requests are waiting over 2 s for their first token.

## Triage

1. On the dashboard, compare **p95 time to first token** with **vLLM replicas and queue**.
   - Queue growing and replicas flat: scaling is stuck (see `llm-request-backlog.md`).
   - Replicas dropped to 0 recently: this is a cold start; expect recovery once the GPU node is ready.
   - Queue empty but TTFT high: the slowness is in front of vLLM (network, CPU on inference-api).
2. Check inference-api resource use:
   ```bash
   kubectl -n llm top pods -l app.kubernetes.io/name=inference-api
   ```

## Mitigate

| Cause | Action |
| --- | --- |
| Frequent cold starts | Raise `scaling.minReplicas` to 1 during business hours, or lengthen `scaledownPeriodSeconds` |
| Sustained load above capacity | Raise `scaling.maxReplicas` and the GPU NodePool limit |
| inference-api CPU throttled | Raise its CPU request or replica count |
| Long prompts | Lower `model.maxModelLen` or enforce `max_tokens` at the API |
