import asyncio
import json
import socket
import sys
from contextlib import nullcontext
from unittest.mock import Mock

import httpx
import pytest

from app.services.knowledge_service import KnowledgeService
from examples.grok_citations import DOCUMENTS, MODEL, QUESTIONS, main, run_demo
from examples.grok_live import OneShotXAITransport, XAI_CHAT_URL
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


@pytest.mark.parametrize(("extra_args", "expected_error"), [
    ([], "--allow-billable"),
    (["--allow-billable"], "XAI_API_KEY"),
])
def test_live_cli_requires_explicit_consent_and_key(monkeypatch, capsys, extra_args, expected_error):
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.setattr(sys, "argv", ["grok_citations", "--live-xai", *extra_args])
    def unexpected_transport(*args, **kwargs):
        pytest.fail("The CLI created a network transport without live opt-in and a key.")
    monkeypatch.setattr(httpx, "AsyncHTTPTransport", unexpected_transport)
    with pytest.raises(SystemExit) as exc:
        main()
    error = str(exc.value) + capsys.readouterr().err
    assert expected_error in error


def test_live_cli_reports_served_model_and_usage_without_key(monkeypatch, capsys):
    seen = []

    def respond(request):
        seen.append(request)
        assert str(request.url) == XAI_CHAT_URL
        assert request.headers["Authorization"] == "Bearer synthetic-live-test-value"
        response = synthetic_reply(request).json()
        response["model"] = "grok-4.3-test"
        response["usage"] = {"prompt_tokens": 90, "completion_tokens": 10, "total_tokens": 100}
        return httpx.Response(200, json=response)

    def transport(*, retries, trust_env):
        assert retries == 0 and trust_env is False
        return httpx.MockTransport(respond)

    monkeypatch.setattr(httpx, "AsyncHTTPTransport", transport)
    monkeypatch.setenv("XAI_API_KEY", "synthetic-live-test-value")
    monkeypatch.setattr(sys, "argv", ["grok_citations", "--live-xai", "--allow-billable"])
    main()
    output = capsys.readouterr().out
    assert "synthetic-live-test-value" not in output
    report = json.loads(output)
    assert len(seen) == 1
    assert report["mode"] == "live_xai" and report["model"] == MODEL
    assert report["served_model"] == "grok-4.3-test" and report["usage"]["total_tokens"] == 100
    assert report["status"] == "answered"


def test_live_transport_rejects_other_urls_and_second_request():
    responder = Mock(return_value=httpx.Response(200, json={"model": "grok-4.3"}))

    async def run():
        transport = OneShotXAITransport(httpx.MockTransport(responder))
        async with httpx.AsyncClient(transport=transport) as client:
            with pytest.raises(ValueError, match="only permits the official"):
                await client.post("https://example.org/v1/chat/completions")
            await client.post(XAI_CHAT_URL)
            with pytest.raises(ValueError, match="only one provider request"):
                await client.post(XAI_CHAT_URL)
        responder.assert_called_once()

    asyncio.run(run())



def test_live_cli_rejects_a_response_without_a_served_grok_model(monkeypatch, capsys):
    monkeypatch.setattr(httpx, "AsyncHTTPTransport", lambda **kwargs: httpx.MockTransport(synthetic_reply))
    monkeypatch.setenv("XAI_API_KEY", "synthetic-live-test-value")
    monkeypatch.setattr(sys, "argv", ["grok_citations", "--live-xai", "--allow-billable"])
    with pytest.raises(SystemExit, match="did not identify a Grok model"):
        main()
    assert not capsys.readouterr().out
