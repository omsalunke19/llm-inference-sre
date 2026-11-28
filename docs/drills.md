# Failure drills

Five LitmusChaos experiments, each with a written hypothesis, the alert it should trigger and the runbook
on-call would follow. Run one with `./scripts/run-drill.sh <name>`. It starts load, injects the fault, measures
time-to-detect and time-to-recover from Prometheus, and drafts a postmortem in `docs/postmortems/`.

| # | Drill | Fault | Expected alert | Runbook |
| --- | --- | --- | --- | --- |
| 01 | `01-vllm-pod-delete` | Kill model-server pods every 30 s for 2 min | none, or `LLMAvailabilitySlowBurn` | [availability](runbooks/llm-availability-burn.md) |
| 02 | `02-gpu-node-drain` | Drain the only GPU node (forces a cold start) | `LLMLatencyFastBurn` | [latency](runbooks/llm-latency-burn.md) |
| 03 | `03-api-network-latency` | +2.5 s network latency on inference-api | `LLMLatencyFastBurn` | [latency](runbooks/llm-latency-burn.md) |
| 04 | `04-api-cpu-hog` | Burn one CPU core in inference-api pods | none expected (I/O-bound service) | [latency](runbooks/llm-latency-burn.md) |
| 05 | `05-vllm-network-loss` | 100% packet loss to the model server | `LLMAvailabilityFastBurn` | [availability](runbooks/llm-availability-burn.md) |

Before the first run:

1. Apply the service account the drills run as: `kubectl apply -f chaos/rbac.yaml`
2. Install the `ChaosExperiment` definitions (pod-delete, node-drain, pod-network-latency, pod-cpu-hog,
   pod-network-loss) into the `llm` namespace from [ChaosHub](https://hub.litmuschaos.io), choosing the
   version that matches the Litmus release in `platform/litmus.yaml`.
3. For drill 02, set `TARGET_NODE` to the GPU node's name (`kubectl get nodes -l workload=gpu`).
