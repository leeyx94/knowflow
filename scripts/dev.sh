#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/common.sh"
kb_find_node
if [ ! -x "$KB_ROOT/backend/.venv/bin/python" ] || [ ! -f "$KB_ROOT/frontend/node_modules/vite/bin/vite.js" ]; then
  echo '请先运行 ./scripts/setup.sh 安装依赖。'
  exit 1
fi
"$KB_ROOT/backend/.venv/bin/python" - <<'PY'
import errno, socket, sys
for port in (8000, 5173):
    with socket.socket() as sock:
        try:
            sock.bind(('127.0.0.1', port))
        except OSError as error:
            if error.errno == errno.EADDRINUSE:
                print(f'端口 {port} 已被占用，请先关闭相应服务后再启动。')
            else:
                print(f'无法启动本地端口 {port}：{error}')
            sys.exit(1)
PY
KB_API_PID=''
KB_WEB_PID=''
kb_stop() {
  trap - EXIT INT TERM
  if [ -n "$KB_API_PID" ]; then kill "$KB_API_PID" 2>/dev/null || true; fi
  if [ -n "$KB_WEB_PID" ]; then kill "$KB_WEB_PID" 2>/dev/null || true; fi
  wait 2>/dev/null || true
}
trap kb_stop EXIT INT TERM
(
  cd "$KB_ROOT/backend"
  exec .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
) &
KB_API_PID=$!
(
  cd "$KB_ROOT/frontend"
  exec "$KB_NODE" node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5173 --strictPort
) &
KB_WEB_PID=$!
echo '知序已启动。页面：http://127.0.0.1:5173  接口说明：http://127.0.0.1:8000/docs'
echo '保持此窗口打开，按 Control+C 停止。'
while kill -0 "$KB_API_PID" 2>/dev/null && kill -0 "$KB_WEB_PID" 2>/dev/null; do
  sleep 1
done
