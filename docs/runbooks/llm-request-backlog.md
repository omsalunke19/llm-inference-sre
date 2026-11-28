# Runbook: LLMRequestBacklog

**Meaning:** more than 20 requests are queued inside vLLM for 5 minutes, so autoscaling isn't keeping up.

1. Is the HTTPScaledObject at max replicas? `kubectl -n llm get hpa,httpscaledobject`
2. Is Karpenter able to launch GPU nodes? `kubectl get nodeclaims -l karpenter.sh/nodepool=gpu`, then check the Karpenter logs for `InsufficientInstanceCapacity`.
3. Short term: raise `scaling.maxReplicas` and the NodePool's `limits.nvidia.com/gpu`.
4. Long term: review `scaling.targetConcurrency` against load-test results.
