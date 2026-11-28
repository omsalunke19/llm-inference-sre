# Cluster add-ons

These Argo CD Applications install what the inference service needs on the cluster built by
[eks-gitops-platform](https://github.com/omsalunke19/eks-gitops-platform). Apply them once:

```bash
kubectl apply -f platform/
```

| File | What it installs |
| --- | --- |
| `keda.yaml` | KEDA and the KEDA HTTP add-on (scale-from-zero on HTTP traffic) |
| `nvidia-device-plugin.yaml` | Exposes `nvidia.com/gpu` on GPU nodes |
| `gpu-nodepool.yaml` | Karpenter NodePool for Spot GPU instances (tainted, scales to zero) |
| `litmus.yaml` | LitmusChaos, which runs the failure drills in `chaos/` |
| `llm-inference.yaml` | This repo's Helm chart |
