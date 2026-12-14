"""验证关键词、融合、过滤边界及对比统计；真实语义质量另跑 BGE 评测。"""
import pytest
from fastapi.testclient import TestClient

from app.evaluation import load_questions
from app.keyword import RRF_K, keyword_search, reciprocal_rank_fusion, tokenize
from app.main import create_app
from test_api import KNOWLEDGE, payload
from test_retrieval import FakeEmbedding, wait_index


def chunk(id, text, title='模拟指南', heading='排查'):
    return {'id': id, 'document_id': id, 'title': title, 'heading': heading, 'text': text}


def test_keyword_preserves_error_codes_and_chinese_phrases():
    assert tokenize('ＡＰＩ ACCESS_DENIED 429 测试环境') == ['api', 'access_denied', '429', '测试', '试环', '环境']
    rows = [chunk('a', 'ACCESS_DENIED 与生产权限'), chunk('b', 'ACCESS_DENIED_OTHER 1429'),
            chunk('c', '429 限流退避'), chunk('d', '测试环境申请与续期')]
    assert [r['id'] for r in keyword_search('access_denied', rows)] == ['a']
    assert [r['id'] for r in keyword_search('429', rows)] == ['c']
    assert keyword_search('测试环境', rows)[0]['id'] == 'd'
    assert keyword_search('不存在的英文 xxxxxxxxx', rows) == []
    assert keyword_search('!!!', rows) == []
    assert keyword_search('查询', []) == []


def test_rrf_uses_rank_not_raw_score_and_deduplicates():
    vectors = [{**chunk('a', 'a'), 'score': .99}, {**chunk('b', 'b'), 'score': .01}]
    keywords = [{**chunk('b', 'b'), 'keyword_score': 1000000}, {**chunk('c', 'c'), 'keyword_score': 1}]
    hits = reciprocal_rank_fusion(vectors, keywords, 5)
    assert [h['id'] for h in hits] == ['b', 'a', 'c']
    assert hits[0]['score'] == pytest.approx(1 / (RRF_K + 2) + 1 / (RRF_K + 1))
    assert hits[0]['vector_score'] == .01 and hits[0]['keyword_score'] == 1000000
    assert hits[0]['vector_rank'] == 2 and hits[0]['keyword_rank'] == 1
    assert hits[-1]['vector_rank'] is None
    assert [h['id'] for h in reciprocal_rank_fusion(vectors, [], 5)] == ['a', 'b']
    assert len(reciprocal_rank_fusion(vectors + [vectors[0]], keywords, 5)) == 3


@pytest.fixture
def hybrid_client(tmp_path):
    model = FakeEmbedding()
    app = create_app(tmp_path / 'hybrid.db', KNOWLEDGE, model)
    with TestClient(app) as client:
        yield client, app, model


def build(client):
    client.post('/api/retrieval/index')
    assert wait_index(client)['state'] == 'ready'


def test_hybrid_input_index_and_published_category_version_boundaries(hybrid_client):
    client, app, _ = hybrid_client
    body = {'query': 'LOCKFILE_MISMATCH', 'mode': 'hybrid', 'top_k': 10}
    assert client.post('/api/retrieval/search', json=body).status_code == 409
    assert client.post('/api/retrieval/search', json={**body, 'mode': 'guess'}).status_code == 422
    assert client.post('/api/evaluation/run', json={'mode': 'guess'}).status_code == 422
    build(client)
    value = client.post('/api/retrieval/search', json={**body, 'category': '构建发布'}).json()
    assert value['mode'] == 'hybrid' and value['score_type'] == 'rrf'
    assert value['configuration']['rrf_k'] == RRF_K
    assert all(h['category'] == '构建发布' for h in value['items'])
    assert any(h['document_id'] == 'kb-005' and h['keyword_rank'] for h in value['items'])
    doc = client.get('/api/documents/kb-005').json()
    update = {k: doc[k] for k in payload()}
    update.update(expected_version=doc['version'], title='新版本锁文件指南')
    client.put('/api/documents/kb-005', json=update)
    hits = client.post('/api/retrieval/search', json=body).json()['items']
    assert all(h['document_id'] != 'kb-005' for h in hits)
    build(client)
    hits = client.post('/api/retrieval/search', json=body).json()['items']
    assert any(h['document_id'] == 'kb-005' and h['version'] == 2 for h in hits)
    update.update(expected_version=2, status='archived')
    client.put('/api/documents/kb-005', json=update)
    hits = client.post('/api/retrieval/search', json=body).json()['items']
    assert all(h['document_id'] != 'kb-005' for h in hits)
    assert app.state.retrieval.search('没有分类', 5, '不存在', 'hybrid')['items'] == []


def test_compare_reuses_one_embedding_and_topk_keeps_same_order(hybrid_client, monkeypatch):
    client, app, model = hybrid_client
    build(client)
    calls = []
    original = model.query

    def counted(query):
        calls.append(query)
        return original(query)

    monkeypatch.setattr(model, 'query', counted)
    both = app.state.retrieval.compare('测试环境', 5, '')
    assert calls == ['测试环境']
    assert both['vector']['score_type'] == 'cosine' and both['hybrid']['score_type'] == 'rrf'
    assert len({h['id'] for h in both['hybrid']['items']}) == len(both['hybrid']['items'])
    one = app.state.retrieval.search('测试环境', 1, '', 'hybrid')
    assert one['items'][0] == both['hybrid']['items'][0]
    old = client.post('/api/retrieval/search', json={'query': '测试环境'}).json()
    assert old['mode'] == 'vector'
    assert [h['id'] for h in old['items']] == [h['id'] for h in both['vector']['items']]


def test_comparison_tracks_gains_losses_and_manual_cases(hybrid_client, monkeypatch):
    client, app, _ = hybrid_client
    build(client)
    questions = {q['question']: q for q in load_questions()}

    def compare(query, top_k, category):
        q = questions[query]
        relevant = q['expected_document_ids'][:1] or ['wrong']
        vector = ['wrong'] if q['id'] == 'q01' else relevant
        hybrid = ['wrong'] if q['id'] == 'q02' else relevant
        return {mode: {'items': [{'id': str(i), 'document_id': doc_id} for i, doc_id in enumerate(ids)],
                       'elapsed_ms': 1} for mode, ids in [('vector', vector), ('hybrid', hybrid)]}

    monkeypatch.setattr(app.state.retrieval, 'compare', compare)
    value = client.post('/api/evaluation/run', json={'top_k': 5, 'mode': 'compare'}).json()
    comparison = value['comparison']
    assert value['mode'] == 'compare' and value['result_mode'] == 'hybrid'
    assert comparison['improved_topk'] == 1 and comparison['regressed_topk'] == 1
    assert comparison['improved_rank'] == 1 and comparison['regressed_rank'] == 1
    assert len(comparison['changes']) == 17
    assert comparison['vector']['questions_scored'] == comparison['hybrid']['questions_scored'] == 17
    assert value['results'][0]['baseline']['topk_hit'] is False
    assert value['results'][0]['topk_hit'] is True
    assert all(r['baseline']['topk_hit'] is None for r in value['results'] if r['status'] == 'manual')


def test_comparison_failure_never_publishes_partial_report(hybrid_client, monkeypatch):
    client, app, _ = hybrid_client
    build(client)

    def broken(*args):
        raise RuntimeError('模拟词面检索失败')

    monkeypatch.setattr(app.state.retrieval, 'compare', broken)
    response = client.post('/api/evaluation/run', json={'mode': 'compare'})
    assert response.status_code == 503 and 'comparison' not in response.json()
