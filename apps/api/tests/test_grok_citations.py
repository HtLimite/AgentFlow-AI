import json
import socket
import sys
from contextlib import nullcontext
from unittest.mock import Mock

import httpx
import pytest

from app.services.knowledge_service import KnowledgeService
from examples.grok_citations import DOCUMENTS, MODEL, QUESTIONS, main, run_demo
from examples.grok_offline import OFFLINE_PROVIDER_ID, offline_api, synthetic_reply


@pytest.fixture
def upstream():
    return Mock(wraps=synthetic_reply)


@pytest.fixture
def local_api(upstream):
    with offline_api(upstream) as client:
        yield client


def test_cited_answer(local_api, upstream, monkeypatch, capsys):
    # Exercise the configured-provider CLI path with the upstream HTTP response mocked.
    monkeypatch.setattr(sys, "argv", ["grok_citations", "--provider-id", str(OFFLINE_PROVIDER_ID)])
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: nullcontext(local_api))
    main()
    result = json.loads(capsys.readouterr().out)
    upstream.assert_called_once()
    request = upstream.call_args.args[0]
    assert str(request.url) == "https://api.x.ai/v1/chat/completions"
    assert request.headers["Authorization"] == "Bearer synthetic-test-value"
    payload = json.loads(request.content)
    assert payload["model"] == MODEL and payload["stream"] is False
    assert result["status"] == "answered"
    assert "09:40" in result["answer"] and "Tuesday" in result["answer"]
    label, source = next(iter(result["citations"].items()))
    assert f"[{label}]" in result["answer"]
    assert source == {"document": "book-cart.txt", "chunk_index": 0, "quote": DOCUMENTS["book-cart.txt"]}


def test_offline_cli_shows_both_outcomes_without_network(monkeypatch, capsys):
    def deny_connection(*args):
        pytest.fail("Offline review tried to open a network connection")

    monkeypatch.setattr(socket.socket, "connect", deny_connection)
    monkeypatch.setattr(sys, "argv", ["grok_citations", "--offline"])
    main()
    report = json.loads(capsys.readouterr().out)
    assert report["mode"] == "offline_mock"
    schedule, fare = report["results"]
    assert schedule["question"] == QUESTIONS["schedule"]
    assert schedule["status"] == "answered" and schedule["citations"]
    assert fare["question"] == QUESTIONS["fare"]
    assert fare["status"] == "insufficient_evidence"
    assert fare["answer"] == "INSUFFICIENT_EVIDENCE" and fare["citations"] == {}
    for result in report["results"]:
        assert {s["document"]: s["quote"] for s in result["retrieved_sources"].values()} == DOCUMENTS


def test_configured_provider_fare_case(local_api, upstream, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["grok_citations", "--provider-id", str(OFFLINE_PROVIDER_ID), "--case", "fare"])
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: nullcontext(local_api))
    main()
    result = json.loads(capsys.readouterr().out)
    upstream.assert_called_once()
    payload = json.loads(upstream.call_args.args[0].content)
    assert json.loads(payload["messages"][1]["content"])["question"] == QUESTIONS["fare"]
    assert result["mode"] == "configured_provider"
    assert result["status"] == "insufficient_evidence" and result["citations"] == {}


@pytest.mark.parametrize("answer", ["09:40 on Tuesday", "Tuesday [S1] [S99]"])
def test_unusable_answers_are_rejected(local_api, upstream, answer):
    upstream.return_value = httpx.Response(200, json={"choices": [{"message": {"content": answer}}]})
    with pytest.raises(ValueError, match="source labels"):
        run_demo(local_api, OFFLINE_PROVIDER_ID, MODEL)


@pytest.mark.parametrize(("case", "answer", "source", "error"), [
    ("schedule", "Tuesday 12:30 [{label}]", "book-cart.txt", "Tuesday 09:40"),
    ("schedule", "Tuesday 09:40 [{label}]", "reading-room.txt", "point to book-cart.txt"),
    ("schedule", "INSUFFICIENT_EVIDENCE", "book-cart.txt", "requires a cited answer"),
    ("fare", "The fare is $3 [{label}]", "book-cart.txt", "insufficient-evidence reply"),
])
def test_fixture_rejects_wrong_answers_with_valid_labels(local_api, upstream, case, answer, source, error):
    def respond(request):
        payload = json.loads(request.content)
        excerpts = json.loads(payload["messages"][1]["content"])["sources"]
        label = next(label for label, item in excerpts.items() if item["document"] == source)
        return httpx.Response(200, json={"choices": [{"message": {"content": answer.format(label=label)}}]})

    upstream.side_effect = respond
    with pytest.raises(ValueError, match=error):
        run_demo(local_api, OFFLINE_PROVIDER_ID, MODEL, case)
    upstream.assert_called_once()


def test_provider_failure_is_visible(local_api, upstream):
    upstream.return_value = httpx.Response(429)
    with pytest.raises(httpx.HTTPStatusError) as exc:
        run_demo(local_api, OFFLINE_PROVIDER_ID, MODEL)
    assert exc.value.response.status_code == 502
    upstream.assert_called_once()


def test_no_retrieval_skips_chat(local_api, upstream, monkeypatch):
    monkeypatch.setattr(KnowledgeService, "search", lambda *args: [])
    with pytest.raises(ValueError, match="No evidence"):
        run_demo(local_api, OFFLINE_PROVIDER_ID, MODEL)
    upstream.assert_not_called()
