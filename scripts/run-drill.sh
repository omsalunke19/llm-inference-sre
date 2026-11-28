#!/usr/bin/env bash
# Runs one failure drill end to end and drafts its postmortem with real timings:
#   1. starts load (k6) so the SLIs have traffic
#   2. applies the ChaosEngine and notes the start time
#   3. polls Prometheus for when an SLO alert fired (time to detect)
#   4. waits for the experiment to end and the error/latency ratios to recover (time to recover)
#   5. writes docs/postmortems/<drill>-<date>.md from the template, timeline filled in
# Usage: ./scripts/run-drill.sh 01-vllm-pod-delete
set -euo pipefail
DRILL="${1:?usage: run-drill.sh <drill-name, e.g. 01-vllm-pod-delete>}"
FILE="chaos/experiments/${DRILL}.yaml"
[[ -f "$FILE" ]] || { echo "no such drill: $FILE" >&2; exit 1; }
PROM="${PROM_URL:-http://127.0.0.1:9090}"
LLM_URL="${LLM_URL:?set LLM_URL to the inference endpoint, e.g. https://llm.example.com}"
OUT="docs/postmortems/${DRILL}-$(date +%F).md"

q() { curl -fsS --get "$PROM/api/v1/query" --data-urlencode "query=$1" | python3 -c 'import json,sys; r=json.load(sys.stdin)["data"]["result"]; print(r[0]["value"][1] if r else "")'; }
now() { date +%s; }

echo "starting load"
k6 run --quiet -e LLM_URL="$LLM_URL" -e DURATION=15m load/chat.js > "/tmp/${DRILL}-k6.txt" 2>&1 &
K6=$!
trap 'kill $K6 2>/dev/null || true' EXIT
sleep 60

T0=$(now)
echo "injecting fault: $DRILL"
kubectl apply -f "$FILE"

DETECTED=""; ALERT=""
for _ in $(seq 1 90); do
  ALERT=$(curl -fsS --get "$PROM/api/v1/query" --data-urlencode 'query=ALERTS{alertstate="firing",alertname=~"LLM.*"}' \
    | python3 -c 'import json,sys; r=json.load(sys.stdin)["data"]["result"]; print(r[0]["metric"]["alertname"] if r else "")')
  if [[ -n "$ALERT" ]]; then DETECTED=$(now); echo "alert fired: $ALERT"; break; fi
  sleep 10
done

echo "waiting for the experiment to finish"
kubectl -n llm wait --for=jsonpath='{.status.engineStatus}'=completed "chaosengine/drill-${DRILL}" --timeout=20m || true
EXP=$(sed -n 's/^    - name: //p' "$FILE" | head -1)
VERDICT=$(kubectl -n llm get chaosresult "drill-${DRILL}-${EXP}" -o jsonpath='{.status.experimentStatus.verdict}' 2>/dev/null || echo unknown)

RECOVERED=""
for _ in $(seq 1 90); do
  ERR=$(q 'llm:availability_errors:ratio_rate5m'); SLOW=$(q 'llm:ttft_slow:ratio_rate5m')
  if python3 -c "import sys; e=float('${ERR:-0}' or 0); s=float('${SLOW:-0}' or 0); sys.exit(0 if e<0.005 and s<0.05 else 1)"; then
    RECOVERED=$(now); break
  fi
  sleep 10
done
kubectl delete -f "$FILE" --ignore-not-found

TTD=$([[ -n "$DETECTED" ]] && echo "$((DETECTED - T0))s" || echo "not detected")
TTR=$([[ -n "$RECOVERED" ]] && echo "$((RECOVERED - T0))s" || echo "not recovered within 15 min")
PEAK_ERR=$(q "max_over_time(llm:availability_errors:ratio_rate5m[30m])")
PEAK_TTFT=$(q "max_over_time(llm:ttft_seconds:p95_5m[30m])")
BUDGET=$(q 'llm:availability:error_budget_remaining')
HYP=$(sed -n 's/^# Hypothesis: //p' "$FILE")

sed -e "s|{{DRILL}}|$DRILL|g" -e "s|{{DATE}}|$(date +%F)|g" -e "s|{{HYPOTHESIS}}|$HYP|" \
    -e "s|{{T0}}|$(date -u -d @"$T0" +%H:%M:%SZ)|" -e "s|{{ALERT}}|${ALERT:-none}|" \
    -e "s|{{TTD}}|$TTD|" -e "s|{{TTR}}|$TTR|" -e "s|{{VERDICT}}|$VERDICT|" \
    -e "s|{{PEAK_ERR}}|${PEAK_ERR:-n/a}|" -e "s|{{PEAK_TTFT}}|${PEAK_TTFT:-n/a}|" -e "s|{{BUDGET}}|${BUDGET:-n/a}|" \
    docs/postmortems/TEMPLATE.md > "$OUT"
echo "drafted $OUT: TTD=$TTD TTR=$TTR. Fill in root cause, impact and action items."
