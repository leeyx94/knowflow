import os
from typing import Literal
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from .database import PostgresStore
from .retrieval import Retrieval
from .evaluation import Evaluation
from .feedback import FeedbackInput, FeedbackStore
from .investigation import EXAMPLES, IDENTIFIER, Investigation, InvestigationInput

from .models import Document, DocumentInput, DocumentList, DocumentUpdate, Statistics, Status
from .store import Store

ROOT = Path(__file__).resolve().parents[2]


def create_app(db_path: Path | None = None, knowledge_dir: Path | None = None, embedder=None, *, postgres: bool = False):
    store_type = PostgresStore if postgres or db_path is None else Store
    store = store_type(db_path or Path(os.getenv('KB_DB_PATH', str(ROOT / 'backend/data/knowledge.db'))))
    retrieval = Retrieval(store, embedder)
    evaluation = Evaluation(retrieval, store)
    feedback = FeedbackStore(store)
    investigation = Investigation(retrieval, store)
    seeds = knowledge_dir or ROOT / 'knowledge'

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        store.initialize(seeds)
        retrieval.initialize()
        feedback.initialize()
        yield
        retrieval.close()

    app = FastAPI(title='知序 KnowFlow · 研发知识库 API', version='0.6.0', lifespan=lifespan,
                  description='文档管理、本地中文向量检索与公开开发题评测。初始资料均为模拟内容，尚未生成 AI 回答。')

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
        mode: Literal['vector', 'hybrid'] = 'vector'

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
            result = retrieval.search(value.query, value.top_k, value.category, value.mode)
            return feedback.capture_search(result, value.top_k, value.category)
        except LookupError as error:
            raise HTTPException(409, str(error)) from error
        except Exception as error:
            import logging
            logging.getLogger(__name__).exception('检索失败')
            raise HTTPException(503, '检索暂时不可用，请检查本地模型与数据库，再重试。') from error

    @app.post('/api/feedback')
    def save_feedback(value: FeedbackInput):
        try:
            result = feedback.save(value)
        except Exception as error:
            import logging
            logging.getLogger(__name__).exception('反馈保存失败')
            raise HTTPException(503, '反馈暂时无法保存，请保留输入并重试。') from error
        if result is None:
            raise HTTPException(404, '找不到这次搜索，请重新检索后再提交反馈。')
        return result

    @app.get('/api/feedback')
    def list_feedback(helpful: bool | None = None, limit: int = Query(20, ge=1, le=100),
                      offset: int = Query(0, ge=0)):
        try:
            return feedback.list(helpful, limit, offset)
        except Exception as error:
            import logging
            logging.getLogger(__name__).exception('反馈读取失败')
            raise HTTPException(503, '反馈记录暂时无法读取，请重试。') from error

    class EvaluationInput(BaseModel):
        model_config = ConfigDict(extra='forbid')
        top_k: int = Field(default=5, ge=1, le=10)
        mode: Literal['vector', 'hybrid', 'compare'] = 'vector'

    @app.get('/api/evaluation/dataset')
    def evaluation_dataset():
        return evaluation.dataset()

    @app.post('/api/evaluation/run')
    def run_evaluation(value: EvaluationInput):
        try:
            return evaluation.run(value.top_k, value.mode)
        except LookupError as error:
            raise HTTPException(409, str(error)) from error
        except Exception as error:
            import logging
            logging.getLogger(__name__).exception('检索评测失败')
            raise HTTPException(503, '评测未完成，未生成命中率报告。请检查本地模型、题库与数据库后重试。') from error

    @app.get('/api/investigations/examples')
    def investigation_examples():
        return {'items': EXAMPLES, 'mode': 'local_demo'}

    @app.get('/api/demo/requests/{request_id}')
    def demo_request(request_id: str, environment: Literal['test', 'production'] = 'test',
                     service: str = Query('release-api', pattern=IDENTIFIER)):
        item = investigation.api.request(environment, service, request_id)
        if item is None:
            raise HTTPException(404, '模拟接口中没有该请求记录，不能据此认定业务未执行。')
        return {'mode': 'local_demo', 'item': item}

    @app.get('/api/demo/deployments/{deployment_id}')
    def demo_deployment(deployment_id: str, environment: Literal['test', 'production'] = 'test',
                        service: str = Query('release-api', pattern=IDENTIFIER)):
        item = investigation.api.deployment(environment, service, deployment_id)
        if item is None:
            raise HTTPException(404, '模拟接口中没有该发布记录。')
        return {'mode': 'local_demo', 'item': item}

    @app.post('/api/investigations')
    def investigate(value: InvestigationInput):
        return investigation.run(value)

    app.state.investigation = investigation
    app.state.retrieval = retrieval
    app.state.store = store
    app.state.feedback = feedback
    return app


app = create_app()
