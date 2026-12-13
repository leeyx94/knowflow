#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/common.sh"
kb_find_node
cd "$KB_ROOT/backend"
.venv/bin/python -m pytest tests -q
cd "$KB_ROOT/frontend"
"$KB_NODE" node_modules/typescript/bin/tsc -b
"$KB_NODE" node_modules/vite/bin/vite.js build
