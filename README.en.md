# AgentFlow-AI

[简体中文](README.md)

AgentFlow-AI is a local development platform for document Q&A and agent workflows. It connects document retrieval, model responses, and execution traces so you can inspect where an answer came from and which step failed. It is a development and demo project, not a hardened public service.

## Review the citation demo

From the repository root, with Python 3.12+ and [uv](https://docs.astral.sh/uv/):

```bash
uv run --directory apps/api python -m examples.grok_citations --offline
```

| Question | What to verify |
| --- | --- |
| When does the book cart leave? | Tuesday at 09:40. The citation points to the exact line in `book-cart.txt`. |
| How much does it cost? | Neither notice gives a fare. The result is `insufficient_evidence` and contains no citations. |

The offline demo runs upload, retrieval, the Chat route, and citation validation. Model replies are scripted; no Docker, database, API key, or inference credits are needed. [Evidence fields, commands, and troubleshooting](docs/grok-citations.md)

## Review with Grok Build

[`AGENTS.md`](AGENTS.md) defines this repository's citation checks and no-key test commands. Follow the [review steps and CI evidence](docs/grok-citations.md#review-the-repository-with-grok-build).

## Verify with the Grok API

With an authorized xAI key and an inference budget, follow the [one-request live check](docs/grok-citations.md#verify-with-xai-without-a-running-agentflow-server). It reports the requested model, the model returned by xAI, token usage, latency, and checked citations. The call can incur charges. CI uses mocked upstream responses; no live inference result is published here.

## Run the full demo

Install Docker with Compose, then run from the repository root:

```bash
cp .env.example .env
docker compose --env-file .env -f deploy/docker-compose.yml up -d --build
bash scripts/verify-compose.sh
```

On Windows, use `Copy-Item .env.example .env` and Git Bash for the verification script.

Open [http://localhost:8080/demo](http://localhost:8080/demo). The dashboard links to the knowledge base, chat, diagnosis, workflows, model settings, and audit views. The console UI is primarily in Chinese.

The stack uses Next.js, React, TypeScript, FastAPI, PostgreSQL with pgvector, and Redis. For deeper implementation details, see the [architecture](docs/architecture.md), [deployment notes](docs/deploy.md), and [verification checklist](docs/verification.md) (in Chinese).
