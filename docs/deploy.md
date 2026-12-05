# Docker Compose 本地演示

在仓库根目录执行：

```bash
cp .env.example .env
docker compose --env-file .env -f deploy/docker-compose.yml up -d --build
bash scripts/verify-compose.sh
```

已有 `.env` 就直接使用，不覆盖。Windows 可用 `Copy-Item` 创建配置，并在 Git Bash 中执行校验脚本。

| 服务 | 本机入口 | 容器内服务地址 |
| --- | --- | --- |
| Nginx 网关 | `127.0.0.1:8080` | `nginx:80` |
| Next.js | `127.0.0.1:3000` | `web:3000` |
| FastAPI | `127.0.0.1:8000` | `api:8000` |
| PostgreSQL + pgvector | `127.0.0.1:5432` | `postgres:5432` |
| Redis | `127.0.0.1:6379` | `redis:6379` |

默认通过 `http://localhost:8080/demo` 进入。Web 也可以从端口 3000 访问，浏览器用同源路由，服务端渲染通过 Docker 内网请求 FastAPI。校验脚本会检查两条入口及真实 PostgreSQL 连接，并核对仪表盘未退回不可用状态。

## 配置与边界

默认栈不再启动未接入 API 的 MinIO 容器。既有 MinIO 容器和数据卷不会被本次仓库改动删除。

- 宿主机运行 API 时用 `DATABASE_URL` 和 `REDIS_URL`；整套 Compose 默认用内部服务名，可通过 `COMPOSE_DATABASE_URL` 和 `COMPOSE_REDIS_URL` 覆盖。自定义 PostgreSQL 凭据时，保证连接串与容器初始化配置一致，并对特殊字符做 URL 编码。
- `.env` 只注入 API，不注入 Web 容器；浏览器包不应含供应商密钥。项目仅用于本机开发，Compose 端口默认绑定回环地址。不要用示例凭据或当前演示鉴权直接开放到公网。
- 只停止容器并保留数据：`docker compose --env-file .env -f deploy/docker-compose.yml down`。不要在已有数据的环境随意加 `-v`。
- 生产部署前需要另外完成真实身份鉴权、租户隔离、凭据轮换、HTTPS 和备份；此仓库不将当前演示标记为生产就绪。
