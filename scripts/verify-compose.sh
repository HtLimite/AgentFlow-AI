#!/usr/bin/env bash
set -euo pipefail

get() {
  curl --fail --silent --show-error --max-time 10 --retry 15 --retry-delay 2 \
    --retry-connrefused "$1"
}

assert_persistent() {
  python3 -c 'import json, sys; data = json.load(sys.stdin); assert data["database"] == "connected" and data["mode"] == "persistent", data'
}

get http://127.0.0.1:3000/health | python3 -c 'import json, sys; assert json.load(sys.stdin)["service"] == "agentflow-api"'
get http://127.0.0.1:3000/api/system/persistence/health | assert_persistent
get http://127.0.0.1:8080/api/system/persistence/health | assert_persistent
get http://127.0.0.1:8080/dashboard | python3 -c 'import sys; html = sys.stdin.read(); assert "数据源：" in html and "unavailable" not in html, "dashboard did not render with a live API"'
printf 'Compose web, proxy and database checks passed.\n'
