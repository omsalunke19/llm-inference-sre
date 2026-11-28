// Steady chat traffic for SLO measurement and drills: k6 run -e LLM_URL=https://llm.example.com load/chat.js
import http from "k6/http";
import { check, sleep } from "k6";

export const options = {
  scenarios: {
    steady: { executor: "constant-arrival-rate", rate: 2, timeUnit: "1s", duration: __ENV.DURATION || "10m",
              preAllocatedVUs: 20, maxVUs: 100 },
  },
  thresholds: {
    http_req_failed: ["rate<0.005"],          // mirrors the 99.5% availability SLO
  },
};

const prompts = ["Summarize what an SLO is in one sentence.", "Give three tips for writing a runbook.",
                 "Explain a canary deployment to a new engineer.", "What is an error budget?"];

export default function () {
  const body = JSON.stringify({ messages: [{ role: "user", content: prompts[Math.floor(Math.random() * prompts.length)] }],
                                max_tokens: 64 });
  const res = http.post(`${__ENV.LLM_URL}/v1/chat/completions`, body,
                        { headers: { "Content-Type": "application/json" }, timeout: "300s" });
  check(res, { "status is 200": (r) => r.status === 200 });
  sleep(0.1);
}
