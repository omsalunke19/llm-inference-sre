import httpx
import pytest
from fastapi.testclient import TestClient

import main


def make_client(handler):
    main.app.state.client = httpx.AsyncClient(base_url="http://upstream", transport=httpx.MockTransport(handler))
    return TestClient(main.app)


def metric(name, **labels):
    return main.REQUESTS.labels(**labels)._value.get() if name == "requests" else None


CHAT = {"messages": [{"role": "user", "content": "hi"}]}


def test_healthz():
    with make_client(lambda r: httpx.Response(200)) as c:
        assert c.get("/healthz").json() == {"status": "ok"}


def test_forwards_with_host_header_and_default_model():
    seen = {}

    def handler(request):
        seen["host"] = request.headers["host"]
        seen["body"] = request.read()
        return httpx.Response(200, json={"choices": [{"message": {"content": "hello"}}]})

    with make_client(handler) as c:
        r = c.post("/v1/chat/completions", json=CHAT)
    assert r.status_code == 200
    assert seen["host"] == main.UPSTREAM_HOST
    assert main.MODEL.encode() in seen["body"]


def test_upstream_down_returns_503_and_counts_error():
    before = metric("requests", code="503", stream="false")

    def handler(request):
        raise httpx.ConnectError("refused")

    with make_client(handler) as c:
        r = c.post("/v1/chat/completions", json=CHAT)
    assert r.status_code == 503
    assert metric("requests", code="503", stream="false") == before + 1


def test_timeout_returns_504():
    def handler(request):
        raise httpx.ReadTimeout("slow")

    with make_client(handler) as c:
        assert c.post("/v1/chat/completions", json=CHAT).status_code == 504


def test_streaming_relays_chunks_and_records_ttft():
    count_before = main.TTFT._sum.get()

    async def events():
        yield b'data: {"x":1}\n\n'
        yield b"data: [DONE]\n\n"

    def handler(request):
        return httpx.Response(200, content=events(), headers={"content-type": "text/event-stream"})

    with make_client(handler) as c:
        r = c.post("/v1/chat/completions", json={**CHAT, "stream": True})
    assert r.status_code == 200
    assert "[DONE]" in r.text
    assert main.TTFT._sum.get() >= count_before


@pytest.mark.parametrize("body", [{}, {"messages": []}, {"messages": "hi"}])
def test_rejects_bad_requests(body):
    with make_client(lambda r: httpx.Response(200)) as c:
        assert c.post("/v1/chat/completions", json=body).status_code == 422
