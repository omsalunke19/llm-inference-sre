# LLM Inference SRE

[![ci](https://github.com/omsalunke19/llm-inference-sre/actions/workflows/ci.yml/badge.svg)](https://github.com/omsalunke19/llm-inference-sre/actions/workflows/ci.yml)
![Kubernetes](https://img.shields.io/badge/Kubernetes-EKS-326CE5)
![vLLM](https://img.shields.io/badge/serving-vLLM-1E88E5)
![SLO](https://img.shields.io/badge/SLO-99.5%25-success)
![License](https://img.shields.io/badge/license-MIT-blue)

Site reliability engineering for an AI workload: an open-source LLM served on Amazon EKS, run against clear
SLOs, and tested by breaking it on purpose.

- **Scales to zero:** the GPU model server (vLLM) runs on Spot GPU nodes that exist only while there is traffic. KEDA's HTTP add-on holds incoming requests, scales vLLM from 0, then forwards them.
- **SLOs with burn-rate alerting:** 99.5% availability, and p95 time-to-first-token ≤ 2 s. Multi-window burn-rate alerts in Prometheus, with a Grafana dashboard showing error budget left.
- **5 failure drills:** LitmusChaos experiments (pod kill, GPU node drain, network latency, CPU starvation, network partition), each with a hypothesis, an expected alert and a runbook. A script measures time-to-detect and time-to-recover and drafts the postmortem.
- **Packaged and tested:** the inference API is a Docker image with unit tests, the whole service is one Helm chart, and the alert rules themselves have unit tests (`promtool test rules`).

Runs on the cluster from [**eks-gitops-platform**](https://github.com/omsalunke19/eks-gitops-platform) (EKS, Karpenter, Argo CD, Prometheus, Gateway API).

---

## Architecture

```mermaid
flowchart LR
    client([Client]) --> gw[Gateway API<br/>HTTPRoute]
    gw --> api[inference-api<br/>2 replicas, CPU<br/>measures SLIs]
    api --> icp[KEDA HTTP interceptor<br/>queues during cold start]
    icp --> vllm[vLLM<br/>GPU, 0..4 replicas]
    icp -.->|pending requests| keda[KEDA]
    keda -.->|scale 0 to N| vllm
    vllm -.->|needs a GPU| karp[Karpenter<br/>Spot g6/g5 nodes]

    api -->|/metrics| prom[Prometheus]
    vllm -->|/metrics| prom
    prom --> rules[SLO recording rules<br/>+ burn-rate alerts]
    rules --> am[Alertmanager]
    prom --> graf[Grafana<br/>SLO dashboard]
    litmus[LitmusChaos<br/>5 drills] -.->|inject faults| vllm
    litmus -.->|inject faults| api
```

**Why there's a separate API in front of vLLM:** SLIs are measured where users feel them. inference-api is
always on and cheap (CPU only), so it sees every request, including the slow ones that arrive while the GPU
pool is cold. It records `llm_requests_total` (availability) and `llm_time_to_first_token_seconds` (latency),
enforces timeouts, and turns upstream failures into clean 503/504 responses.

---

## SLOs

| SLO | Target | Error budget (30 days) |
| --- | --- | --- |
| Availability: non-5xx responses | 99.5% | 0.5% of requests |
| Latency: first token within 2 s | 95% of requests | 5% of requests |

| Alert | Fires when | Severity |
| --- | --- | --- |
| `LLMAvailabilityFastBurn` / `LLMLatencyFastBurn` | 1 h and 5 m burn rate > 14.4× | page |
| `LLMAvailabilitySlowBurn` / `LLMLatencySlowBurn` | 6 h and 30 m burn rate > 6× | ticket |
| `LLMInferenceApiDown` | no inference-api pod is up for 2 m | page |
| `LLMRequestBacklog` | > 20 requests queued in vLLM for 5 m | ticket |

The details and reasoning are in [docs/slos.md](docs/slos.md). Every alert links to a [runbook](docs/runbooks/).

---

## Failure drills

| # | Fault | Hypothesis |
| --- | --- | --- |
| 01 | Kill vLLM pods every 30 s | Brief errors only; probes and the interceptor queue keep it under the page threshold |
| 02 | Drain the GPU node | Forces a cold start; requests queue instead of failing, and the latency alert fires |
| 03 | +2.5 s latency on inference-api | TTFT passes 2 s and `LLMLatencyFastBurn` pages |
| 04 | CPU hog on inference-api | Latency rises, errors don't (the API is I/O-bound with 2 replicas) |
| 05 | 100% packet loss to vLLM | 503/504s and `LLMAvailabilityFastBurn` pages within minutes |

```bash
make drill D=02-gpu-node-drain LLM_URL=https://llm.example.com
```

The drill script starts k6 load, injects the fault, polls Prometheus for when an alert fires (time to detect)
and when the SLIs recover (time to recover), then writes `docs/postmortems/<drill>-<date>.md` with the
timeline and impact filled in. You finish the root cause and action items. See [docs/drills.md](docs/drills.md).

---

## Repository layout

| Path | Contents |
| --- | --- |
| `app/` | inference-api: FastAPI proxy with streaming, SLI metrics and timeouts; Dockerfile; unit tests |
| `charts/llm-inference/` | Helm chart: vLLM Deployment, KEDA `HTTPScaledObject`, inference-api, HTTPRoute, ServiceMonitors, SLO `PrometheusRule`, Grafana dashboard |
| `platform/` | Argo CD Applications for KEDA, the KEDA HTTP add-on, the NVIDIA device plugin, LitmusChaos, the GPU NodePool and this chart |
| `chaos/` | Five LitmusChaos `ChaosEngine` drills and their RBAC |
| `scripts/run-drill.sh` | Runs a drill end to end and drafts the postmortem |
| `load/chat.js` | k6 load test that mirrors the availability SLO |
| `tests/` | promtool unit tests proving the burn-rate alerts fire, and stay quiet, when they should |
| `docs/` | SLOs, drills, runbooks, postmortem template |

---

## Deploy

**You need:** a cluster from [eks-gitops-platform](https://github.com/omsalunke19/eks-gitops-platform), kubectl, Helm, and k6 for load tests.

> **Cost:** GPU Spot nodes (g6.xlarge) cost money only while vLLM has replicas. With `minReplicas: 0` and a
> 10-minute scale-down, an idle cluster pays nothing for GPUs.

```bash
# 1. Point the chart at your image registry
#    (ECR URL from eks-gitops-platform: terraform output ecr_repository_url)
sed -i "s#REPLACE_ECR_REPOSITORY_URL#<your-ecr-url>#" charts/llm-inference/values.yaml
git commit -am "chore: set ECR repository" && git push

# 2. Install KEDA, the GPU node pool, Litmus and the chart through Argo CD
make install

# 3. Send traffic; the first request cold-starts a GPU node and loads the model
make load LLM_URL=https://llm.example.com
```

The model defaults to `Qwen/Qwen2.5-1.5B-Instruct` (Apache-2.0, fits one 24 GB GPU). Change `model.name` in
`charts/llm-inference/values.yaml` to serve another one.

## Local checks

```bash
make test     # inference-api unit tests (8 tests)
make lint     # helm lint, yamllint, shellcheck
```

CI also renders the chart, validates the SLO rules with `promtool check rules`, runs the alert unit tests, and
scans the image with Trivy. All actions are pinned to commit SHAs.

## License

MIT
