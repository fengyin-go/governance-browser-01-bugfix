#!/usr/bin/env bash
# 用最新代码重启干净种子状态的后端（后台常驻），供仓库 Playwright 套件使用。
set -u
pkill -f "uvicorn app.main:app" 2>/dev/null || true
sleep 1
mkdir -p /tmp/rel-acceptance
cd /workspace/backend
nohup /workspace/backend/.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 \
  > /tmp/rel-acceptance/backend-pw.log 2>&1 &
for i in $(seq 1 60); do
  if curl -s -m 3 http://127.0.0.1:8000/api/health >/dev/null 2>&1; then
    echo "backend ready after ${i} tries"
    curl -s http://127.0.0.1:8000/api/health; echo
    exit 0
  fi
  sleep 0.5
done
echo "backend failed to start" >&2
tail -30 /tmp/rel-acceptance/backend-pw.log >&2
exit 1
