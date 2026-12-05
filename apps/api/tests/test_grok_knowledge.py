import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.main import app
from app.services.grok_knowledge_service import persistent_knowledge_service, provider_adapter

ROUTE = "/api/knowledge-bases/12/query/grok"
PAYLOAD = {"question": "When does the cart leave?", "model_id": 7, "confirm_send": True}
CHUNKS = [
    {"document": "book-cart.txt", "chunk_index": 4, "content": "The cart leaves Tuesday at 09:40.", "score": 0.9},
    {"document": "reading-room.txt", "chunk_index": 0, "content": "The reading room opens Saturdays.", "score": 0.6},
]


@pytest.fixture
def grok_api(monkeypatch):
    model = SimpleNamespace(id=7, model_name="grok-4.3")
    provider = SimpleNamespace(name="xAI test")
    session = AsyncMock()
    rows = Mock()
    rows.one_or_none.return_value = (model, provider)
    rows.all.return_value = [(model, provider)]
    session.execute.return_value = rows
    search = AsyncMock(return_value=CHUNKS)
    chat = AsyncMock(return_value=SimpleNamespace(content=json.dumps({
        "status": "answered", "answer": "Tuesday at 09:40.", "citations": ["S1"],
    })))
    monkeypatch.setitem(app.dependency_overrides, get_db, lambda: session)
    monkeypatch.setattr(persistent_knowledge_service, "search_locally", search)
    monkeypatch.setattr(provider_adapter, "chat", chat)
    with TestClient(app) as client:
        yield client, session, rows, search, chat


def test_grok_returns_only_cited_raw_excerpts(grok_api):
    client, session, _, search, chat = grok_api
    response = client.post(ROUTE, json=PAYLOAD)
    assert response.status_code == 200
    result = response.json()
    assert result["mode"] == "grok" and result["remote_called"] is True
    assert result["status"] == "answered"
    assert result["citations"] == result["evidence"] == [{**CHUNKS[0], "index": 1, "label": "S1"}]
    search.assert_awaited_once_with(session, 12, PAYLOAD["question"], 5)
    chat.assert_awaited_once()
    _, messages, _, *_ = chat.await_args.args
    sent = json.loads(messages[-1].content)
    assert sent == {"question": PAYLOAD["question"], "excerpts": {"S1": CHUNKS[0]["content"], "S2": CHUNKS[1]["content"]}}


def test_grok_models_expose_no_payment_or_key_data(grok_api):
    client, _, _, _, _ = grok_api
    assert client.get("/api/knowledge-bases/grok-models").json() == [
        {"id": 7, "model": "grok-4.3", "provider": "xAI test"},
    ]


@pytest.mark.parametrize("override", [{"confirm_send": False}, {"question": "   "}, {"model_id": 0}])
def test_invalid_or_unconfirmed_request_does_not_call_provider(grok_api, override):
    client, _, _, search, chat = grok_api
    assert client.post(ROUTE, json={**PAYLOAD, **override}).status_code == 422
    search.assert_not_awaited()
    chat.assert_not_awaited()


def test_unavailable_model_does_not_search_or_call_provider(grok_api):
    client, _, rows, search, chat = grok_api
    rows.one_or_none.return_value = None
    assert client.post(ROUTE, json=PAYLOAD).status_code == 400
    search.assert_not_awaited()
    chat.assert_not_awaited()


def test_no_local_evidence_skips_xai(grok_api):
    client, _, _, search, chat = grok_api
    search.return_value = []
    result = client.post(ROUTE, json=PAYLOAD).json()
    assert result["status"] == "insufficient_evidence" and result["remote_called"] is False
    assert result["citations"] == []
    chat.assert_not_awaited()


def test_xai_can_abstain_and_returns_no_citations(grok_api):
    client, _, _, _, chat = grok_api
    chat.return_value = SimpleNamespace(content='{"status":"insufficient_evidence","answer":"","citations":[]}')
    result = client.post(ROUTE, json=PAYLOAD).json()
    assert result["status"] == "insufficient_evidence" and result["remote_called"] is True
    assert result["evidence"] == []


@pytest.mark.parametrize("content", [
    'plain text without citations',
    '{"status":"answered","answer":"Tuesday.","citations":[]}',
    '{"status":"answered","answer":"Tuesday.","citations":["S1","S900"]}',
    '{"status":"answered","answer":"Tuesday [S900].","citations":["S1"]}',
])
def test_grok_rejects_unverifiable_format_or_unknown_labels(grok_api, content):
    client, _, _, _, chat = grok_api
    chat.return_value = SimpleNamespace(content=content)
    response = client.post(ROUTE, json=PAYLOAD)
    assert response.status_code == 502
    assert content not in response.text


def test_provider_failure_is_not_reported_as_an_answer(grok_api):
    client, _, _, _, chat = grok_api
    chat.side_effect = RuntimeError("private provider detail")
    response = client.post(ROUTE, json=PAYLOAD)
    assert response.status_code == 502
    assert "private provider detail" not in response.text
    chat.assert_awaited_once()
