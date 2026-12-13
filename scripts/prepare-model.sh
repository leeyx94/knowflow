#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/common.sh"
cd "$KB_ROOT/backend"
.venv/bin/python - <<'PY'
from fastembed import TextEmbedding
from app.embedding import MODEL, CACHE
model = TextEmbedding(model_name=MODEL, cache_dir=str(CACHE), threads=2)
vector = next(model.query_embed('如何排查生产发布权限不足？'))
print(f'本地中文模型已准备好，向量维度：{len(vector)}。后续检索不需要联网或 API 密钥。')
PY
