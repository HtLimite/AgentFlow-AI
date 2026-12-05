# AgentFlow-AI

[English README](README.en.md)

AgentFlow-AI 是一套本地可运行的知识库问答与智能体工作流平台。它把文档上传、检索、模型回答和执行审计串起来，方便验证回答来自哪段原文，以及自动化在哪一步失败。它是开发与演示项目，不是可直接公开部署的生产服务。

## 先验证引用问答

需要 Python 3.12+ 和 [uv](https://docs.astral.sh/uv/)。在仓库根目录执行：

```bash
uv run --directory apps/api python -m examples.grok_citations --offline
```

| 问题 | 预期结果 |
| --- | --- |
| 图书车何时出发？ | 每周二 09:40，引用指向 `book-cart.txt` 的原句。 |
| 乘坐要多少钱？ | 资料未提及价格，返回 `insufficient_evidence`，不编答案。 |

离线命令运行真实的上传、检索、问答路由和引用校验；模型响应由测试脚本模拟，不需要 Docker、数据库或密钥。[引用样例、结果字段与失败诊断](docs/grok-citations.md)

## 用 Grok Build 审查

仓库的 [`AGENTS.md`](AGENTS.md) 给出了无密钥检查和引用验收规则。[评审步骤与 CI 证据](docs/grok-citations.md#review-the-repository-with-grok-build)

## 使用真实 Grok API

已有授权密钥和用量预算时，可以按[真实调用说明](docs/grok-citations.md#verify-with-xai-without-a-running-agentflow-server)运行单请求验证。它不需要启动 Docker，输出会区分请求模型和 xAI 实际返回的模型，并记录用量、耗时与引用。这条路径可能计费；仓库的 CI 模拟上游，没有公开的真实推理实测结果。

## 运行完整界面

需要 Docker Compose。在仓库根目录执行：

```bash
cp .env.example .env
docker compose --env-file .env -f deploy/docker-compose.yml up -d --build
bash scripts/verify-compose.sh
```

Windows 可用 `Copy-Item .env.example .env`；校验脚本可在 Git Bash 中运行。

打开 [http://localhost:8080/demo](http://localhost:8080/demo)。可从「知识库」体验文档问答，从「项目诊断」分析粘贴的日志和配置，或查看工作流、模型设置及审计记录。若要在宿主机热更新界面和 API，请走[本地开发模式](docs/local-development.md)。

## 工程入口

- [架构与模块边界](docs/architecture.md)
- [启动、配置与隔离边界](docs/deploy.md)
- [验收步骤](docs/verification.md)
- [已验证能力与已知限制](docs/current-status.md)

主要技术：Next.js、React、TypeScript、FastAPI、PostgreSQL、pgvector、Redis。
