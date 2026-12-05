import json
import sys
from contextlib import nullcontext
from functools import partial
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import routes_knowledge
from app.core.database import get_db
from app.core.security import encrypt_secret
from app.main import app
from app.models.domain import ModelProvider
from app.services import rag_service
from app.services.knowledge_service import KnowledgeService
from examples.grok_citations import DOCUMENTS, MODEL, main, run_demo


@pytest.fixture
def local_api(monkeypatch):
    # Exercise the actual upload/query fallback with a fresh store and no database socket.
    knowledge = KnowledgeService()
    monkeypatch.setattr(routes_knowledge, "knowledge_service", knowledge)
    monkeypatch.setattr(rag_service, "knowledge_service", knowledge)
    provider = ModelProvider(id=7, name="xAI mock", provider_type="openai-compatible",
                             enabled=True, base_url="https://api.x.ai/v1",
                             api_key_encrypted=encrypt_secret("synthetic-test-value"))
    session = AsyncMock(spec=AsyncSession)

    def get_entity(entity, identifier):
        if entity is ModelProvider:
            return provider if identifier == provider.id else None
        raise SQLAlchemyError("offline test")

    session.get.side_effect = get_entity
    session.commit.side_effect = SQLAlchemyError("offline test")
    session.execute.side_effect = SQLAlchemyError("offline test")
    session.scalars.return_value = Mock(first=Mock(return_value=None))
    session.__aenter__.return_value = session
    monkeypatch.setattr(rag_service, "AsyncSessionLocal", lambda: session)
    monkeypatch.setitem(app.dependency_overrides, get_db, lambda: session)
    with TestClient(app) as client:
        yield client


def mock_xai(monkeypatch, status=200, answer=None):
    requests = []

    def respond(request):
        requests.append(request)
        assert str(request.url) == "https://api.x.ai/v1/chat/completions"
        assert request.headers["Authorization"] == "Bearer synthetic-test-value"
        payload = json.loads(request.content)
        assert payload["model"] == MODEL and payload["stream"] is False
        prompt = json.loads(payload["messages"][1]["content"])
        sources = prompt["sources"]
        assert {item["document"]: item["quote"] for item in sources.values()} == DOCUMENTS
        cart = next(key for key, source in sources.items() if source["document"] == "book-cart.txt")
        content = f"The cart leaves at 09:40 every Tuesday [{cart}]." if answer is None else answer
        return httpx.Response(status, json={"choices": [{"message": {"content": content}}]})

    # Only the wire response is fabricated. The production adapter builds and parses the exchange.
    client = partial(httpx.AsyncClient, transport=httpx.MockTransport(respond), trust_env=False)
    monkeypatch.setattr(httpx, "AsyncClient", client)
    return requests


def test_cited_answer(local_api, monkeypatch, capsys):
    calls = mock_xai(monkeypatch)
    monkeypatch.setattr(sys, "argv", ["grok_citations", "--provider-id", "7"])
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: nullcontext(local_api))
    main()
    result = json.loads(capsys.readouterr().out)
    assert len(calls) == 1
    assert "09:40" in result["answer"] and "Tuesday" in result["answer"]
    label, source = next(iter(result["citations"].items()))
    assert f"[{label}]" in result["answer"]
    assert source == {"document": "book-cart.txt", "chunk_index": 0, "quote": DOCUMENTS["book-cart.txt"]}
    print("\nOFFLINE MOCK · synthetic provider response\n" + json.dumps(result, indent=2))


@pytest.mark.parametrize("answer", ["09:40 on Tuesday", "Tuesday [S1] [S99]", "INSUFFICIENT_EVIDENCE"])
def test_unusable_answers_are_rejected(local_api, monkeypatch, answer):
    mock_xai(monkeypatch, answer=answer)
    with pytest.raises(ValueError, match="source labels|insufficient evidence"):
        run_demo(local_api, 7, MODEL)


def test_provider_failure_is_visible(local_api, monkeypatch):
    calls = mock_xai(monkeypatch, status=429)
    with pytest.raises(httpx.HTTPStatusError) as exc:
        run_demo(local_api, 7, MODEL)
    assert exc.value.response.status_code == 502
    assert len(calls) == 1


def test_no_retrieval_skips_chat(local_api, monkeypatch):
    monkeypatch.setattr(KnowledgeService, "search", lambda *args: [])
    calls = mock_xai(monkeypatch)
    with pytest.raises(ValueError, match="No evidence"):
        run_demo(local_api, 7, MODEL)
    assert not calls
