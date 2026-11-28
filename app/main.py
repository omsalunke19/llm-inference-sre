"""inference-api: a thin, always-on gateway in front of the vLLM model server.

Why it exists:
- It is the SLO measurement point. Every request is counted (availability SLI) and its
  time-to-first-token is recorded (latency SLI), including requests that arrive while the
  GPU pool is scaled to zero and has to cold-start.
- It forwards to the KEDA HTTP add-on interceptor, which holds the request, scales vLLM up
  from zero, then proxies it through. The GPU deployment can therefore sit at 0 replicas.
- It enforces timeouts and turns upstream failures into clean 503/504 responses.
"""
import os
import time
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

UPSTREAM_URL = os.getenv("UPSTREAM_URL", "http://keda-add-ons-http-interceptor-proxy.keda:8080")
UPSTREAM_HOST = os.getenv("UPSTREAM_HOST", "vllm.llm.svc.cluster.local")
MODEL = os.getenv("MODEL", "Qwen/Qwen2.5-1.5B-Instruct")
# Long enough to absorb a cold start (GPU node + model load), short enough to fail clearly.
TIMEOUT_S = float(os.getenv("UPSTREAM_TIMEOUT_SECONDS", "300"))

REQUESTS = Counter("llm_requests_total", "Chat completion requests", ["code", "stream"])
TTFT = Histogram(
    "llm_time_to_first_token_seconds", "Time from request to first token",
    buckets=(0.1, 0.25, 0.5, 1, 2, 4, 8, 15, 30, 60, 120, 300),
)
DURATION = Histogram(
    "llm_request_duration_seconds", "Total request duration",
    buckets=(0.25, 0.5, 1, 2, 4, 8, 15, 30, 60, 120, 300),
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not hasattr(app.state, "client"):
        app.state.client = httpx.AsyncClient(base_url=UPSTREAM_URL, timeout=httpx.Timeout(TIMEOUT_S, connect=10))
    yield
    await app.state.client.aclose()


app = FastAPI(title="inference-api", lifespan=lifespan)


def _headers() -> dict:
    return {"Host": UPSTREAM_HOST, "Content-Type": "application/json"}


@app.get("/healthz")
async def healthz():
    return {"status": "ok"}


@app.get("/metrics")
async def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/v1/chat/completions")
async def chat(request: Request):
    body = await request.json()
    if not isinstance(body.get("messages"), list) or not body["messages"]:
        raise HTTPException(status_code=422, detail="messages must be a non-empty list")
    body.setdefault("model", MODEL)
    stream = bool(body.get("stream"))
    client: httpx.AsyncClient = app.state.client
    start = time.perf_counter()

    if not stream:
        try:
            upstream = await client.post("/v1/chat/completions", json=body, headers=_headers())
        except httpx.TimeoutException:
            return _fail(504, "model server timed out", start, stream)
        except httpx.TransportError:
            return _fail(503, "model server unavailable", start, stream)
        elapsed = time.perf_counter() - start
        REQUESTS.labels(str(upstream.status_code), "false").inc()
        DURATION.observe(elapsed)
        if upstream.status_code < 500:
            TTFT.observe(elapsed)
        return JSONResponse(upstream.json(), status_code=upstream.status_code)

    # Streaming: send the request, then relay server-sent events as they arrive.
    try:
        req = client.build_request("POST", "/v1/chat/completions", json=body, headers=_headers())
        upstream = await client.send(req, stream=True)
    except httpx.TimeoutException:
        return _fail(504, "model server timed out", start, stream)
    except httpx.TransportError:
        return _fail(503, "model server unavailable", start, stream)

    if upstream.status_code >= 400:
        await upstream.aread()
        REQUESTS.labels(str(upstream.status_code), "true").inc()
        await upstream.aclose()
        return JSONResponse({"error": upstream.text}, status_code=upstream.status_code)

    async def relay():
        first = True
        code = "200"
        try:
            async for chunk in upstream.aiter_raw():
                if first:
                    TTFT.observe(time.perf_counter() - start)
                    first = False
                yield chunk
        except httpx.TransportError:
            code = "502"   # stream broke mid-response: counts against availability
        finally:
            REQUESTS.labels(code, "true").inc()
            DURATION.observe(time.perf_counter() - start)
            await upstream.aclose()

    return StreamingResponse(relay(), media_type="text/event-stream")


def _fail(code: int, message: str, start: float, stream: bool) -> JSONResponse:
    REQUESTS.labels(str(code), str(stream).lower()).inc()
    DURATION.observe(time.perf_counter() - start)
    return JSONResponse({"error": message}, status_code=code)
