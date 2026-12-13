import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from .database import PostgresStore
from .retrieval import Retrieval

from .models import Document, DocumentInput, DocumentList, DocumentUpdate, Statistics, Status
from .store import Store

ROOT = Path(__file__).resolve().parents[2]


def create_app(db_path: Path | None = None, knowledge_dir: Path | None = None, embedder=None, *, postgres: bool = False):
    store_type = PostgresStore if postgres or db_path is None else Store
    store = store_type(db_path or Path(os.getenv('KB_DB_PATH', str(ROOT / 'backend/data/knowledge.db'))))
    retrieval = Retrieval(store, embedder)
    seeds = knowledge_dir or ROOT / 'knowledge'

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        store.initialize(seeds)
        retrieval.initialize()
        yield
        retrieval.close()

    app = FastAPI(title='知序 KnowFlow · 研发知识库 API', version='0.2.0', lifespan=lifespan,
                  description='第二周：文档分段、本地中文向量模型与 pgvector 检索。初始资料均为模拟内容，尚未生成 AI 回答。')

    @app.get('/api/health')
    def health():
        store.stats()  # 同时确认数据库可读取，而非仅返回固定状态。
        return {'status': 'ok', 'storage': getattr(store, 'dialect', 'sqlite'), 'ai_enabled': False}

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

    class SearchInput(BaseModel):
        model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')
        query: str = Field(min_length=2, max_length=300)
        top_k: int = Field(default=5, ge=1, le=10)
        category: str = Field(default='', max_length=30)

    @app.get('/api/retrieval/status')
    def retrieval_status():
        return retrieval.status()

    @app.post('/api/retrieval/index', status_code=202)
    def rebuild_index():
        if not retrieval.start():
            raise HTTPException(409, '索引正在建立，请稍候')
        return {'message': '正在建立索引'}

    @app.get('/api/documents/{document_id}/chunks')
    def document_chunks(document_id: str):
        if store.get(document_id) is None:
            raise HTTPException(404, '找不到这篇文档')
        return {'items': retrieval.current_chunks(document_id)}

    @app.post('/api/retrieval/search')
    def search(value: SearchInput):
        try:
            return retrieval.search(value.query, value.top_k, value.category)
        except LookupError as error:
            raise HTTPException(409, str(error)) from error
        except Exception as error:
            import logging
            logging.getLogger(__name__).exception('检索失败')
            raise HTTPException(503, '检索暂时不可用，请检查本地模型与数据库，再重试。') from error

    app.state.retrieval = retrieval
    app.state.store = store
    return app


app = create_app()
