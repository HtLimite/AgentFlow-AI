#!/usr/bin/env bash
set -euo pipefail

get() {
  local attempt body
  for attempt in {1..20}; do
    if body=$(curl --fail --silent --show-error --max-time 5 "$1"); then
      printf '%s\n' "$body"
      return 0
    fi
    sleep 2
  done
  return 1
}

assert_persistent() {
  python3 -c 'import json, sys; data = json.load(sys.stdin); assert data["database"] == "connected" and data["mode"] == "persistent", data'
}

get http://127.0.0.1:3000/health | python3 -c 'import json, sys; assert json.load(sys.stdin)["service"] == "agentflow-api"'
get http://127.0.0.1:3000/api/system/persistence/health | assert_persistent
get http://127.0.0.1:8080/api/system/persistence/health | assert_persistent
get http://127.0.0.1:8080/dashboard | python3 -c 'import sys; html = sys.stdin.read(); assert "数据源：" in html and "unavailable" not in html, "dashboard did not render with a live API"'
get http://127.0.0.1:8080/knowledge | python3 -c 'import sys; assert "Grok 引用问答" in sys.stdin.read()'
get http://127.0.0.1:8080/api/knowledge-bases/grok-models | python3 -c 'import json, sys; assert isinstance(json.load(sys.stdin), list)'
printf 'Compose web, proxy and database checks passed.\n'
