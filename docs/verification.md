# 验收与验证

## 验收目标

本项目当前验收分为五层：

```txt
Docker 基础设施 → uv 后端 → 持久化接口验收 → 项目诊断闭环 → 构建测试 → 页面验收
```

V6 的主验收路径必须启动 Docker 基础设施。内存 fallback 只用于开发兜底，不能作为主要验收结论。

## 0. 启动 Docker 基础设施

Windows：

```cmd
scripts\dev-infra.cmd
```

Linux / macOS / Git Bash：

```bash
bash scripts/dev-infra.sh
```

等价命令：

```bash
docker compose -f deploy/docker-compose.yml --env-file .env up -d postgres redis
```

检查：

```bash
docker ps
```

需要看到：

```txt
agentflow-postgres
agentflow-redis
```

## 1. 启动 uv 后端

Windows：

```cmd
scripts\dev-api-uv.cmd
```

Linux / macOS / Git Bash：

```bash
bash scripts/dev-api-uv.sh
```

等价命令：

```bash
cd apps/api
uv sync
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

检查：

```bash
curl http://localhost:8000/health
curl http://localhost:8000/api/system/persistence/health
```

## 2. 一键接口验收

Windows：

```cmd
scripts\verify-local.cmd
```

Linux / macOS / Git Bash：

```bash
bash scripts/verify-local.sh
```

当前脚本覆盖 16 步：

| 步骤 | 验证内容 | 接口 |
|---|---|---|
| 1 | 后端健康检查 | `GET /health` |
| 2 | 系统模块健康检查 | `GET /api/system/health/full` |
| 3 | 严格持久化健康检查 | `GET /api/system/persistence/health` |
| 4 | RBAC 请求上下文 | `GET /api/system/rbac/context` |
| 5 | 模型运行时健康检查 | `GET /api/system/model-runtime/health` |
| 6 | Dashboard 聚合 | `GET /api/dashboard/summary` |
| 7 | 项目诊断演示 | `GET /api/project-diagnosis/demo` |
| 8 | 知识库列表 | `GET /api/knowledge-bases` |
| 9 | 知识库 RAG 问答 | `POST /api/knowledge-bases/1/query` |
| 10 | 工具列表 | `GET /api/tools` |
| 11 | Agent 工具调用与持久化审计 | `POST /api/agents/1/chat` |
| 12 | 工具审计统计 | `GET /api/audit/tools/summary` |
| 13 | 工具审计记录 | `GET /api/audit/tools` |
| 14 | Prompt 列表 | `GET /api/prompts` |
| 15 | Workflow 运行 | `POST /api/workflows/1/run` |
| 16 | Eval 评测运行 | `POST /api/evals/runs` |

通过标准：

```txt
AgentFlow-AI V6 diagnosis verification completed.
```

## 3. 项目诊断专项验收

项目诊断是当前最贴近真实使用的功能闭环。它不依赖真实模型 API Key，默认使用本地规则识别常见 DevOps 问题。

演示接口：

```bash
curl http://localhost:8000/api/project-diagnosis/demo
```

需要看到：

- `severity` 为 `critical` 或 `warning`。
- `signals` 中有识别到的问题信号。
- `actions` 中有优先修复动作。
- `next_verification` 中有修复后的验收命令。
- `artifacts` 中包含 `diagnosis-report.md`。

## 4. 后端测试

```bash
cd apps/api
uv run python -m compileall app
uv run python -m pytest
```

根目录脚本：

```bash
pnpm test:api
```

## 5. 前端构建

```bash
pnpm --filter @agentflow/web build
```

或：

```bash
pnpm build:web
```

用于验证：

- Next.js 是否能生产构建。
- TypeScript 是否通过。
- 页面和组件 import 是否正常。

## 6. 页面验收

| 页面 | 验收点 |
|---|---|
| `/demo` | 可看到在线演示动线 |
| `/showcase` | 可看到作品展示入口 |
| `/dashboard` | 可看到调用量、Token、耗时、失败率等看板信息 |
| `/diagnosis` | 可输入日志和配置片段，返回问题信号、修复动作、验收命令和诊断报告 |
| `/settings` | 可新增供应商，供应商固定格式字段为下拉选项，API Key 脱敏回显 |
| `/chat` | 可发送问题并收到后端回答 |
| `/knowledge` | 可上传 txt/md/pdf，问答返回引用来源 |
| `/agents` | 可看到 Agent 调用工具链路、trace_id、persistent_audit_id |
| `/workflows` | 可看到 React Flow 画布、拖拽节点、连线和运行结果 |
| `/audit` | 可查看数据库优先的工具调用审计记录与详情 |
| `/prompts` | 可测试 Prompt 变量渲染 |
| `/evals` | 可运行 Prompt/Eval 对比 |
| `/verification` | 页面内系统体检通过 |

### Grok 发送授权的离线浏览器回归

在仓库根目录使用 Node.js 20+ 和 pnpm 9+。首次安装依赖和 Chromium 需要联网。

```bash
pnpm install --no-frozen-lockfile
pnpm exec playwright install --only-shell chromium
pnpm test:browser
```

后续只需执行 `pnpm test:browser`。Playwright 在 `127.0.0.1:3100` 启动 Next.js，从 `/demo` 点击进入 `/knowledge`，在浏览器中拦截 API 请求。无需 FastAPI、Docker 或密钥。

用例检查改题、切换模型、知识库或回答方式后必须重新授权，也覆盖新建或刷新后自动切换知识库的情况。测试核对发送次数、请求体和图书车原文引用，并模拟 502 后的重试。结果仅验证前端行为，无法证明真实模型推理或服务端检索正确。

## 7. PDF / RAG 专项验收

- 上传 PDF 后不再出现 `%PDF-1.7`、`FlateDecode` 这类二进制内容。
- 扫描版 PDF 无文本时能返回明确错误，而不是入库乱码。
- RAG 回答里有 `citations`、`document`、`score`、`chunk_index`。
- RAG debug 中能看到当前检索策略。

## 8. 完整 Docker 模式

完整 Docker 模式不是当前推荐开发方式，但仍保留用于部署演示：

```bash
docker compose -f deploy/docker-compose.yml --env-file .env up -d --build
```

注意：完整 Compose 会注入容器内网地址；本机 uv 配置保持不变。详见[部署说明](deploy.md)。

## 9. 常见判断

### 接口返回 fallback 或 strategy=local_vector

说明数据库不可用或相关表未初始化。先启动基础设施：

```cmd
scripts\dev-infra.cmd
```

再重启 uv 后端。

### Health 通过，但 persistence health 失败

这说明后端进程启动了，但数据库没有连通或表结构没初始化。检查 Docker Desktop、PostgreSQL 容器和 `.env` 地址。

### 项目诊断只返回通用建议

说明输入证据不足。补充后端启动日志、服务状态、环境变量名、docker-compose、Nginx 配置或构建报错片段后再分析。
