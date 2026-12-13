import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query

from .models import Document, DocumentInput, DocumentList, DocumentUpdate, Statistics, Status
from .store import Store

ROOT = Path(__file__).resolve().parents[2]


def create_app(db_path: Path | None = None, knowledge_dir: Path | None = None):
    store = Store(db_path or Path(os.getenv('KB_DB_PATH', str(ROOT / 'backend/data/knowledge.db'))))
    seeds = knowledge_dir or ROOT / 'knowledge'

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        store.initialize(seeds)
        yield

    app = FastAPI(title='知序 KnowFlow · 研发知识库 API', version='0.1.0', lifespan=lifespan,
                  description='第一周：文档管理与关键词搜索。全部初始资料均为模拟内容，尚未接入 AI。')

    @app.get('/api/health')
    def health():
        store.stats()  # 同时确认数据库可读取，而非仅返回固定状态。
        return {'status': 'ok', 'storage': 'sqlite', 'ai_enabled': False}

    @app.get('/api/stats', response_model=Statistics)
    def stats():
        return store.stats()

    @app.get('/api/documents', response_model=DocumentList)
    def documents(q: str = Query('', max_length=200), category: str = Query('', max_length=30),
                  status: Status | None = None):
        items = store.list(q.strip(), category.strip(), status)
        return {'items': items, 'total': len(items)}

    @app.get('/api/documents/{document_id}', response_model=Document)
    def document(document_id: str):
        result = store.get(document_id)
        if result is None:
            raise HTTPException(404, '找不到这篇文档')
        return result

    @app.post('/api/documents', response_model=Document, status_code=201)
    def create_document(value: DocumentInput):
        return store.create(value)

    @app.put('/api/documents/{document_id}', response_model=Document)
    def update_document(document_id: str, value: DocumentUpdate):
        state, result = store.update(document_id, value)
        if state == 'missing':
            raise HTTPException(404, '找不到这篇文档')
        if state == 'conflict':
            raise HTTPException(409, '文档已被其他页面修改，请重新打开文档后再编辑。你的输入仍保留。')
        return result

    return app


app = create_app()
