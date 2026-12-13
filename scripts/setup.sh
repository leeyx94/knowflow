#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/common.sh"
kb_find_node
kb_find_pnpm
KB_PYTHON="${KB_PYTHON:-python3}"
if ! "$KB_PYTHON" -c 'import sys; assert sys.version_info >= (3, 12)' 2>/dev/null; then
  KB_PYTHON="$KB_BUNDLED/python/bin/python3"
fi
if ! "$KB_PYTHON" -c 'import sys; assert sys.version_info >= (3, 12)' 2>/dev/null; then
  echo '请先安装 Python 3.12 或以上版本。'
  exit 1
fi
"$KB_PYTHON" -m venv "$KB_ROOT/backend/.venv"
"$KB_ROOT/backend/.venv/bin/python" -m pip install -r "$KB_ROOT/backend/requirements.txt"
cd "$KB_ROOT/frontend"
"$KB_PNPM" install --frozen-lockfile
"$KB_ROOT/scripts/prepare-model.sh"
echo '安装完成。回到项目目录运行 ./scripts/dev.sh。'
