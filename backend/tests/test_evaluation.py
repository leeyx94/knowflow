"""验证指标含义和错误边界；假向量只用于接口测试，不宣称语义质量。"""
import pytest
from fastapi.testclient import TestClient

from app.evaluation import Evaluation, load_questions, summarize_results
from app.main import create_app
from app.models import DocumentInput
from test_api import KNOWLEDGE, payload
from test_retrieval import FakeEmbedding, wait_index


@pytest.fixture
def evaluation_client(tmp_path):
    app = create_app(tmp_path / 'evaluation.db', KNOWLEDGE, FakeEmbedding())
    with TestClient(app) as client:
        yield client, app


def build(client):
    assert client.post('/api/retrieval/index').status_code == 202
    assert wait_index(client)['state'] == 'ready'


def test_dataset_and_required_index_and_input(evaluation_client):
    client, _ = evaluation_client
    questions = client.get('/api/evaluation/dataset').json()['questions']
    assert len(questions) == 20
    assert sum(q['kind'] == 'retrieval' for q in questions) == 17
    assert len({q['id'] for q in questions}) == 20
    assert client.post('/api/evaluation/run', json={'top_k': 5}).status_code == 409
    for value in [{'top_k': 0}, {'top_k': 11}, {'top_k': 5, 'category': '账号权限'}]:
        assert client.post('/api/evaluation/run', json=value).status_code == 422


def test_known_ranks_misses_and_manual_cases(evaluation_client, monkeypatch):
    client, app = evaluation_client
    build(client)
    questions = {q['question']: q for q in load_questions()}

    def search(query, top_k, category):
        q = questions[query]
        expected = q['expected_document_ids']
        # q01 在第3个片段首次命中；q02 完全未命中；其余普通题第1条命中。
        ids = ['wrong', 'wrong', expected[0]] if q['id'] == 'q01' else ['wrong'] if q['id'] == 'q02' else expected[:1]
        return {'items': [{'id': str(i), 'document_id': doc_id} for i, doc_id in enumerate(ids[:top_k])], 'elapsed_ms': 2}

    monkeypatch.setattr(app.state.retrieval, 'search', search)
    report = client.post('/api/evaluation/run', json={'top_k': 5}).json()
    assert report['questions_scored'] == 17 and report['questions_manual'] == 3
    assert report['top1_hits'] == 15 and report['topk_hits'] == 16
    assert report['mrr_at_k'] == pytest.approx((15 + 1 / 3) / 17)
    assert report['results'][0]['first_relevant_rank'] == 3
    assert report['document_versions']['kb-001'] == 1
    manual = [row for row in report['results'] if row['kind'] != 'retrieval']
    assert all(row['status'] == 'manual' and row['topk_hit'] is None for row in manual)
    smaller = client.post('/api/evaluation/run', json={'top_k': 1}).json()
    assert smaller['topk_hits'] == 15 and smaller['results'][0]['first_relevant_rank'] is None


def test_pending_index_and_unpublished_expected_documents(evaluation_client):
    client, _ = evaluation_client
    build(client)
    client.post('/api/documents', json=payload())
    assert client.post('/api/evaluation/run', json={'top_k': 5}).status_code == 409
    build(client)
    doc = client.get('/api/documents/kb-003').json()
    client.put('/api/documents/kb-003', json={**{k: doc[k] for k in payload()},
                                           'status': 'archived', 'expected_version': doc['version']})
    report = client.post('/api/evaluation/run', json={'top_k': 5}).json()
    assert report['questions_invalid'] == 3
    assert report['questions_scored'] == 14
    assert [row['id'] for row in report['results'] if row['status'] == 'invalid'] == ['q03', 'q04', 'q17']


def test_search_failure_does_not_publish_partial_metrics(evaluation_client, monkeypatch):
    client, app = evaluation_client
    build(client)

    def broken(*args):
        raise RuntimeError('模型失败，不应生成部分成功率')

    monkeypatch.setattr(app.state.retrieval, 'search', broken)
    response = client.post('/api/evaluation/run', json={'top_k': 5})
    assert response.status_code == 503 and 'results' not in response.json()


def test_concurrent_run_and_index_change_are_rejected(evaluation_client, monkeypatch):
    client, app = evaluation_client
    build(client)
    evaluation = Evaluation(app.state.retrieval, app.state.store)
    evaluation.lock.acquire()
    with pytest.raises(LookupError, match='正在运行'):
        evaluation.run(5)
    evaluation.lock.release()
    original = app.state.retrieval.search

    def changed(*args):
        # 在查询执行期间模拟一次文档修改，报告必须作废。
        value = original(*args)
        app.state.store.create(DocumentInput(**payload()))
        return value

    monkeypatch.setattr(app.state.retrieval, 'search', changed)
    response = client.post('/api/evaluation/run', json={'top_k': 5})
    assert response.status_code == 409 and 'results' not in response.json()


def test_no_scored_cases_produces_null_metrics():
    summary = summarize_results([{'status': 'manual'}, {'status': 'invalid'}], 5)
    assert summary['questions_scored'] == 0
    assert summary['top1_document_hit_rate'] is None
    assert summary['topk_document_hit_rate'] is None
    assert summary['mrr_at_k'] is None
