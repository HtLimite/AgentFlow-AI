# Ask Grok about the Lantern Library

The demo asks two questions about two short fictional library notices. One question can be answered from the passages. The other checks how the example handles a missing fact.

## Run and verify both cases offline

From the repository root, with uv and Python 3.12 or newer:

```bash
uv run --directory apps/api python -m examples.grok_citations --offline
```

The JSON report starts with `"mode": "offline_mock"`. Both cases run through FastAPI in-process with the in-memory knowledge store. A synthetic provider returns scripted responses through HTTPX’s mock transport. No database, xAI credential or inference call is required. Dependencies are downloaded on first use.

1. **Schedule.** Look for `"status": "answered"` and `Tuesday 09:40 [S#]` (the number is assigned at retrieval time). Match the label in the answer to its entry in `citations`. The entry gives the filename `book-cart.txt`, zero-based chunk index `0`, and the quote “The Lantern Library book cart leaves at 09:40 every Tuesday.” Labels follow retrieval order and can vary.
2. **Fare.** Look for `"status": "insufficient_evidence"`, `"answer": "INSUFFICIENT_EVIDENCE"`, and `"citations": {}`. Read both passages in `retrieved_sources`: one gives the cart schedule and the other gives the reading room hours. Neither gives a fare. The empty citations field records that no passage supports a price.

Run just one case by appending `--case schedule` or `--case fare`. Both modes enforce these two fixture expectations. A valid label alone cannot pass: a wrong time, a citation to the reading-room notice, an unanswered schedule, or any asserted fare causes a nonzero exit. The checks use these fixed documents, not a general-purpose measure of citation correctness. The offline cases are scripted. Measuring Grok’s behavior still requires live responses.

## Review the repository with Grok Build

The root [`AGENTS.md`](../AGENTS.md) tells reviewers what makes a citation valid and which commands can run without a key. [Grok Build documents support for repository-level AGENTS.md](https://docs.grok.com/build/features/project-rules). Start with a narrowly scoped review:

> Run the offline citation demo. Trace the schedule citation to the passage and explain why neither notice answers the fare question. Check the API and CLI boundary and cite the file and test for any issue you find. Do not run a live API request.

The [GitHub CI run summary](https://github.com/HtLimite/AgentFlow-AI/actions/workflows/ci.yml) includes both named fixture outcomes for the commit under review. It does not establish that Grok Build was used to write the code or that real Grok inference passed. For follow-up testing, record the commit, case, expected outcome, observed source, and (for an authorized live run) the model xAI actually returned. Never attach keys or private input.

## Verify with xAI without a running AgentFlow server

If you already have an authorized xAI API key and a budget, set `XAI_API_KEY` in the environment using your usual secret manager. Do not put it in the command, a report, or the repository. From the repository root:

```bash
uv run --directory apps/api python -m examples.grok_citations --live-xai --allow-billable
```

This makes one potentially billable request to `https://api.x.ai/v1/chat/completions`, with no automatic retry and only synthetic data. The knowledge store and API run in-process; no database or deployment is needed. The JSON output labels this mode `live_xai` and includes the requested model, the model reported by xAI (`served_model`), token usage, latency, and checked citations. A provider or fixture failure exits nonzero. Use `--case fare` for a separate call, or `--model` for a Grok chat model available to your account. CI exercises this path with mocked upstream HTTP; the maintainers have not run a real request for this example.

## Use a configured xAI provider

Use a disposable local AgentFlow instance with PostgreSQL, the API listening on `127.0.0.1:8000`, and no configured embedding model if you want retrieval to use local embeddings. Each run creates one knowledge base and two documents. The final chat request sends the synthetic question and retrieved passages to xAI. Only run it with an authorized existing credential and an available inference budget. [Local setup](local-development.md)

1. In `/settings`, select **xAI / Grok**, check the base URL is `https://api.x.ai/v1`, and save the enabled provider with your existing key. Get the numeric ID from the provider list in `GET /api/model-providers` via the local Swagger UI at `/docs`.
2. From `apps/api`, run the following, replacing `7` with that ID. The example explicitly sends the model name. Use `--model` to select another available Grok chat model for your account.

```bash
uv run python -m examples.grok_citations --provider-id 7 --model grok-4.3 --case schedule
```

Use `--case fare` to ask the unsupported question in a separate run. Each command sends one chat request. The output is marked `configured_provider`. The configured model determines the answer.

The existing adapter uses xAI’s OpenAI-compatible Chat Completions endpoint. xAI lists that endpoint as legacy. The example uses an explicit provider ID so it can verify which configuration handled the request. [xAI Chat Completions](https://docs.grok.com/developers/model-capabilities/legacy/chat-completions) · [Grok 4.3](https://docs.x.ai/developers/models/grok-4.3)

## Troubleshooting

| Observed result | What to check |
| --- | --- |
| Connection refused or a provider lookup fails | Check the local API, PostgreSQL and the ID of the enabled xAI provider. |
| No evidence retrieved | Inspect the uploaded documents and the knowledge query. The demo stops before chat. |
| Chat returns HTTP 502 | The adapter failed to complete a provider request. Check the configured endpoint, model access, credential and quota. |
| Missing or unknown source label, wrong time or source, or unsupported fare | The demo exits with an error instead of reporting a pass. Recheck the question, passages and model behavior; do not treat the response as evidence. |

Run all demo cases with `uv run python -m pytest -q tests/test_grok_citations.py`. The local checks cover the HTTP contract, citation mapping and the explicit opt-in live request boundary with mocked xAI responses. Live Grok API availability, authentication, latency and answer quality remain unverified.
