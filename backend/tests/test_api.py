import json

import pytest
from fastapi.testclient import TestClient

from datahub_copilot.api import create_app


@pytest.fixture(scope="module")
def client(settings, engine):
    with TestClient(create_app(settings, engine=engine)) as c:
        yield c


def _events(response) -> list[dict]:
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def test_health(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["llm_backend"] == "mock"
    assert body["data_source"] == "sample"
    assert body["catalog"]["classes"] == 6


def test_retrieve(client):
    body = client.post("/api/retrieve", json={"query": "how to use getObjects"}).json()
    assert "getObjects" in body["entities"]["functions"]
    assert body["items"] and body["context"]


def test_chat_streams_sources_tokens_and_done(client):
    payload = {
        "messages": [{"role": "user", "content": "write a script that traces a message with msgtrace"}]
    }
    with client.stream("POST", "/api/chat", json=payload) as response:
        response.read()
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = _events(response)
    assert events[0]["type"] == "sources"
    assert any(i["title"] == "msgtrace" for i in events[0]["items"])
    assert any(e["type"] == "token" for e in events)
    assert events[-1]["type"] == "done"
    text = "".join(e["text"] for e in events if e["type"] == "token")
    assert "Demo mode" in text


def test_chat_without_rag_has_no_sources(client):
    payload = {"messages": [{"role": "user", "content": "hello"}], "options": {"use_rag": False}}
    with client.stream("POST", "/api/chat", json=payload) as response:
        response.read()
    assert all(e["type"] != "sources" for e in _events(response))


def test_chat_rejects_assistant_last(client):
    payload = {"messages": [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}]}
    assert client.post("/api/chat", json=payload).status_code == 422
