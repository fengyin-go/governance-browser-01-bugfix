#!/usr/bin/env bash
# 每个验收场景都用干净的种子后端重启，保证 REL 编号与节点数确定。
# 用法：run-scenario.sh <normal503|freeze|interrupt> [base_url]
set -u
SCENARIO="${1:?scenario required}"
BASE_URL="${2:-http://127.0.0.1:5173}"
ROOT=/workspace
PY="$ROOT/backend/.venv/bin/python"

# 停掉旧后端（本脚本命令行不含 uvicorn 模式串，pkill 不会误杀自身）。
pkill -f "uvicorn app.main:app" 2>/dev/null || true
sleep 1

cd "$ROOT/backend"
nohup "$PY" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 \
  > /tmp/rel-acceptance/backend-${SCENARIO}.log 2>&1 &
BACKEND_PID=$!

for i in $(seq 1 40); do
  if curl -s -m 2 http://127.0.0.1:8000/api/health >/dev/null 2>&1; then
    echo "backend ready (pid $BACKEND_PID) after ${i} tries"
    break
  fi
  sleep 0.5
done

curl -s http://127.0.0.1:8000/api/health; echo

E2E_BASE_URL="$BASE_URL" E2E_API_BASE="http://127.0.0.1:8000" \
  node "$ROOT/verify/acceptance.mjs" "$SCENARIO"
RC=$?

echo "scenario=$SCENARIO rc=$RC"
exit $RC
