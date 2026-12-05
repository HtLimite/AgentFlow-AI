#!/usr/bin/env bash
set -euo pipefail

echo "Starting AgentFlow-AI infrastructure: postgres redis"
docker compose -f deploy/docker-compose.yml --env-file .env up -d postgres redis

echo "Infrastructure started."
echo "PostgreSQL: localhost:5432"
echo "Redis: localhost:6379"
