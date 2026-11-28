# Deploys onto the cluster built by github.com/omsalunke19/eks-gitops-platform.
.PHONY: help install drill load test lint render

help:
	@echo "make install          install KEDA, GPU node pool, Litmus and this chart through Argo CD"
	@echo "make load LLM_URL=... run steady k6 load"
	@echo "make drill D=01-vllm-pod-delete LLM_URL=...   run one failure drill and draft its postmortem"
	@echo "make test lint render local checks"

install:
	kubectl apply -f platform/
	kubectl apply -f chaos/rbac.yaml

load:
	k6 run -e LLM_URL=$(LLM_URL) load/chat.js

drill:
	kubectl -n monitoring port-forward svc/kube-prometheus-stack-prometheus 9090 >/dev/null 2>&1 & \
	  sleep 3; LLM_URL=$(LLM_URL) ./scripts/run-drill.sh $(D); kill %1

test:
	cd app && python -m pytest -q

render:
	helm template llm charts/llm-inference --namespace llm

lint:
	helm lint charts/llm-inference
	yamllint -c .yamllint .
	shellcheck scripts/*.sh
