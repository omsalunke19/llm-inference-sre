# Runbook: LLMInferenceApiDown

**Meaning:** Prometheus can't scrape any inference-api pod. Every request is failing.

1. `kubectl -n llm get pods -l app.kubernetes.io/name=inference-api`
2. If the pods are pending, check node capacity (`kubectl get nodes`, Karpenter logs).
3. If they're crash looping: `kubectl -n llm logs deploy/inference-api --previous`
4. If a bad image was deployed, revert the image-tag commit; Argo CD redeploys the previous version.
5. Confirm recovery: the alert clears and `sum(up{service="inference-api"})` is 2 again.
