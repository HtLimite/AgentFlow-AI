# AgentFlow-AI repository instructions

- Run API checks from the repository root: `uv run --directory apps/api python -m pytest`.
- Run the no-key citation demo: `uv run --directory apps/api python -m examples.grok_citations --offline`.
- Review citation changes against both fixtures. The schedule must be Tuesday at 09:40, and the citation must point to the book-cart notice. The fare is not in either passage and must return `insufficient_evidence` with no citations. A syntactically valid label is not proof that its source supports the answer.
- Treat `offline_mock` and mocked CI as application evidence, not proof of Grok inference. Do not start a live xAI request, reuse a GitHub secret, or include credentials in a report. A live verification needs an authorized key and explicit approval for possible API charges.
- Keep the Chinese and English READMEs consistent about commands, model provenance, and verification limits. The Compose stack is a local demo, not a production authentication boundary.
