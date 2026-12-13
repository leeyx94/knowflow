#!/usr/bin/env bash
# 由其他脚本载入；仅设置本项目的变量。
KB_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KB_BUNDLED="$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies"

kb_find_pnpm() {
  if command -v pnpm >/dev/null 2>&1; then
    KB_PNPM="$(command -v pnpm)"
  elif [ -x "$KB_BUNDLED/bin/fallback/pnpm" ]; then
    KB_PNPM="$KB_BUNDLED/bin/fallback/pnpm"
  else
    echo '请先安装 pnpm 11，再重新运行。'
    exit 1
  fi
}

kb_find_node() {
  if command -v node >/dev/null 2>&1; then
    KB_NODE="$(command -v node)"
  elif [ -x "$KB_BUNDLED/node/bin/node" ]; then
    KB_NODE="$KB_BUNDLED/node/bin/node"
  else
    echo '请先安装 Node.js 24，再重新运行。'
    exit 1
  fi
}
