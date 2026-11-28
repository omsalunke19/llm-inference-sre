# Runbook: LLMAvailabilityFastBurn / LLMAvailabilitySlowBurn

**Meaning:** more than 0.5% of chat requests are failing (5xx) fast enough to exhaust the 30-day error budget
early. Fast burn pages; slow burn opens a ticket.

## Triage (first 5 minutes)

1. Open the **LLM inference: SLOs** Grafana dashboard. Is the error ratio still rising or already falling?
2. Which status codes?
   - **503:** inference-api can't reach the model server (interceptor down, no vLLM replicas, network).
   - **504:** the model server is too slow or stuck cold-starting.
   - **500:** a vLLM error (out of GPU memory, bad request shape).
3. Check the model server:
   ```bash
   kubectl -n llm get deploy vllm -o wide
   kubectl -n llm get pods -l app.kubernetes.io/name=vllm
   kubectl -n llm logs -l app.kubernetes.io/name=vllm --tail=100
   ```
4. Check the scale-from-zero path:
   ```bash
   kubectl -n keda get pods
   kubectl -n llm get httpscaledobject vllm -o yaml | grep -A5 status
   kubectl get nodeclaims -l karpenter.sh/nodepool=gpu
   ```

## Mitigate

| Cause | Action |
| --- | --- |
| No GPU capacity (Spot interrupted or unavailable) | Karpenter falls back to on-demand; if it can't, add instance types to `platform/gpu-nodepool.yaml` |
| vLLM out of memory / crash looping | Lower `model.gpuMemoryUtilization` or `model.maxModelLen` in values and sync |
| Interceptor pods down | `kubectl -n keda rollout restart deploy keda-add-ons-http-interceptor` |
| Bad release | Revert the commit in Git; Argo CD rolls back |

## After

Write a postmortem from `docs/postmortems/TEMPLATE.md` if more than 10% of the monthly budget was spent.
