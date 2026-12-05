# Ask Grok about the Lantern Library

The synthetic notices contain two schedules. The book cart leaves at 09:40 every Tuesday. The reading room opens at 12:30 every Saturday. The question is “When does the Lantern Library book cart leave?” Check the answer against the quoted passage and its filename. The source label is assigned for each query, so its number may vary.

## Run the offline example

From the repository root, with uv and Python 3.12 or newer:

```bash
cd apps/api
uv run python -m pytest -q -s tests/test_grok_citations.py::test_cited_answer
```

The test calls the FastAPI app in-process, using its in-memory knowledge fallback, a synthetic provider record and a mocked xAI HTTP response. It uploads both files, calls the knowledge query endpoint, then passes the resulting excerpts through the Chat endpoint and its OpenAI-compatible adapter. No Docker, key or inference credits are needed. Dependencies are downloaded on first use.

Under `OFFLINE MOCK`, the answer cites a passage such as `[S1]`. Find that label in `citations` to see `book-cart.txt`, chunk `0`, and the exact sentence. The demo checks that every bracketed label exists among the retrieved sources. A human can use the quotes to verify whether they support the answer. The built-in Eval page uses its own heuristic judge.

## Use a configured xAI provider

Use a disposable local AgentFlow instance with PostgreSQL, the API listening on `127.0.0.1:8000`, and no configured embedding model if you want retrieval to use local embeddings. Each run creates one knowledge base and two documents. The final chat request sends the synthetic question and retrieved passages to xAI. Only run it with an authorized existing credential and an available inference budget. [Local setup](local-development.md)

1. In `/settings`, select **xAI / Grok**, check the base URL is `https://api.x.ai/v1`, and save the enabled provider with your existing key. Get the numeric ID from the provider list in `GET /api/model-providers` via the local Swagger UI at `/docs`.
2. From `apps/api`, run the following, replacing `7` with that ID. The example explicitly sends the model name. Use `--model` to select another available Grok chat model for your account.

```bash
uv run python -m examples.grok_citations --provider-id 7 --model grok-4.3
```

The existing adapter uses xAI’s OpenAI-compatible Chat Completions endpoint. xAI lists that endpoint as legacy. The example uses an explicit provider ID so it can verify which configuration handled the request. [xAI Chat Completions](https://docs.grok.com/developers/model-capabilities/legacy/chat-completions) · [Grok 4.3](https://docs.x.ai/developers/models/grok-4.3)

## Troubleshooting

| Observed result | What to check |
| --- | --- |
| Connection refused or a provider lookup fails | Check the local API, PostgreSQL and the ID of the enabled xAI provider. |
| No evidence retrieved | Inspect the uploaded documents and the knowledge query. The demo stops before chat. |
| Chat returns HTTP 502 | The adapter failed to complete a provider request. Check the configured endpoint, model access, credential and quota. |
| Missing or unknown source label, or insufficient evidence | The demo exits with an error. Inspect the source passages before treating the response as a cited answer. |

Run all demo cases with `uv run python -m pytest -q tests/test_grok_citations.py`. The local checks cover the HTTP contract and citation mapping. Live Grok API availability, authentication, latency and answer quality remain unverified.
