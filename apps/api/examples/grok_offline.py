"""Process-local harness and scripted replies for the Grok citation example."""

import json
from contextlib import ExitStack, contextmanager
from functools import partial
from unittest.mock import AsyncMock, Mock, patch

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import routes_chat, routes_knowledge
from app.core.database import get_db
from app.core.security import encrypt_secret
from app.main import app
from app.models.domain import ModelProvider
from app.services import rag_service
from app.services.knowledge_service import KnowledgeService
from app.services.observability_service import ObservabilityService
from examples.grok_citations import QUESTIONS

OFFLINE_PROVIDER_ID = 7


def synthetic_reply(request: httpx.Request) -> httpx.Response:
    """Two scripted outcomes; resolve the citation label from the actual retrieval order."""
    payload = json.loads(request.content)
    prompt = json.loads(payload["messages"][1]["content"])
    content = "INSUFFICIENT_EVIDENCE"
    if prompt["question"] == QUESTIONS["schedule"]:
        for label, source in prompt["sources"].items():
            if source["document"] == "book-cart.txt":
                content = f"Tuesday 09:40 [{label}]"
                break
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


@contextmanager
def offline_api(respond):
    with fixture_api(httpx.MockTransport(respond), "synthetic-test-value", "xAI mock") as client:
        yield client


@contextmanager
def fixture_api(transport, credential, provider_name):
    knowledge = KnowledgeService()
    provider = ModelProvider(id=OFFLINE_PROVIDER_ID, name=provider_name, provider_type="openai-compatible",
                             enabled=True, base_url="https://api.x.ai/v1",
                             api_key_encrypted=encrypt_secret(credential))
    session = AsyncMock(spec=AsyncSession)

    def get_entity(entity, identifier):
        if entity is ModelProvider:
            return provider if identifier == provider.id else None
        raise SQLAlchemyError("offline demo")

    session.get.side_effect = get_entity
    session.commit.side_effect = SQLAlchemyError("offline demo")
    session.execute.side_effect = SQLAlchemyError("offline demo")
    session.scalars.return_value = Mock(first=Mock(return_value=None))
    session.__aenter__.return_value = session
    client = partial(httpx.AsyncClient, transport=transport, trust_env=False, follow_redirects=False)
    with ExitStack() as stack:
        stack.enter_context(patch.dict(app.dependency_overrides, {get_db: lambda: session}))
        stack.enter_context(patch.object(routes_knowledge, "knowledge_service", knowledge))
        stack.enter_context(patch.object(rag_service, "knowledge_service", knowledge))
        stack.enter_context(patch.object(rag_service, "AsyncSessionLocal", lambda: session))
        stack.enter_context(patch.object(routes_chat, "observability_service", ObservabilityService()))
        stack.enter_context(patch.object(httpx, "AsyncClient", client))
        yield stack.enter_context(TestClient(app))
