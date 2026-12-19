#!/bin/sh
set -e

PORT="${PORT:-8000}"
python -m uvicorn app.main:app --host 0.0.0.0 --port "$PORT" &
UVICORN_PID=$!

# SEED_DEMO=1 时在首次启动后导入演示数据（4 张知识卡 + 3 道题），重复运行只会更新变更。
if [ "${SEED_DEMO:-0}" = "1" ]; then
  ready=0
  i=0
  while [ "$i" -lt 40 ]; do
    if python - "$PORT" <<'PY'
import sys, urllib.request
try:
    urllib.request.urlopen("http://127.0.0.1:%s/" % sys.argv[1], timeout=1).read(1)
except Exception:
    sys.exit(1)
PY
    then
      ready=1
      break
    fi
    i=$((i + 1))
    sleep 1
  done
  if [ "$ready" = "1" ]; then
    BASE="http://127.0.0.1:$PORT" python scripts/seed_demo.py || echo "demo seed failed (ignored)"
  else
    echo "server not ready, skip demo seed"
  fi
fi

wait "$UVICORN_PID"
