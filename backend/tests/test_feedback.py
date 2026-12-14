from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from test_api import KNOWLEDGE, payload
from test_retrieval import FakeEmbedding, wait_index


@pytest.fixture
def feedback_client(tmp_path):
    path = tmp_path / 'feedback.db'
    app = create_app(path, KNOWLEDGE, FakeEmbedding())
    with TestClient(app) as client:
        client.post('/api/retrieval/index')
        assert wait_index(client)['state'] == 'ready'
        yield client, app, path


def search(client, **changes):
    response = client.post('/api/retrieval/search', json={'query': '测试环境如何续期', 'mode': 'hybrid', **changes})
    assert response.status_code == 200
    return response.json()


def test_feedback_uses_server_snapshot_and_is_saved_only_after_submit(feedback_client):
    client, _, _ = feedback_client
    result = search(client)
    assert result['search_id'] and result['items']
    assert client.get('/api/feedback').json()['total'] == 0
    response = client.post('/api/feedback', json={
        'search_id': result['search_id'], 'helpful': False, 'comment': '  续期审批步骤还不够清楚  '})
    assert response.status_code == 200
    saved = response.json()
    assert saved['helpful'] is False and saved['comment'] == '续期审批步骤还不够清楚'
    assert saved['search']['query'] == result['query']
    assert saved['search']['mode'] == 'hybrid' and saved['search']['top_k'] == 5
    assert saved['search']['items'] == result['items']
    assert client.get('/api/feedback').json()['items'][0] == saved


def test_duplicate_retry_update_and_concurrent_submissions_do_not_duplicate(feedback_client):
    client, _, _ = feedback_client
    result = search(client)
    body = {'search_id': result['search_id'], 'helpful': False, 'comment': '还没解决'}
    first = client.post('/api/feedback', json=body).json()
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: client.post('/api/feedback', json=body), range(2)))
    assert all(r.status_code == 200 and r.json()['id'] == first['id'] for r in responses)
    updated = client.post('/api/feedback', json={**body, 'helpful': True, 'comment': '补充核对后找到了'}).json()
    assert updated['id'] == first['id'] and updated['created_at'] == first['created_at']
    assert updated['helpful'] is True and updated['comment'] == '补充核对后找到了'
    data = client.get('/api/feedback').json()
    assert data['stats'] == {'total': 1, 'helpful': 1, 'unhelpful': 0}


@pytest.mark.parametrize('changes', [
    {'helpful': 'false'}, {'helpful': 0}, {'helpful': None}, {'comment': 'x' * 1001},
    {'search_id': 'not-a-search-id'}, {'query': '伪造问题'}, {'items': []},
])
def test_feedback_rejects_invalid_or_client_rewritten_context(feedback_client, changes):
    client, _, _ = feedback_client
    result = search(client)
    response = client.post('/api/feedback', json={'search_id': result['search_id'], 'helpful': True, **changes})
    assert response.status_code == 422
    assert client.get('/api/feedback').json()['total'] == 0


def test_unknown_search_empty_results_and_missing_rating(feedback_client):
    client, _, _ = feedback_client
    assert client.post('/api/feedback', json={'search_id': str(uuid4()), 'helpful': False}).status_code == 404
    result = search(client, category='不存在的分类')
    assert result['items'] == []
    assert client.post('/api/feedback', json={'search_id': result['search_id']}).status_code == 422
    saved = client.post('/api/feedback', json={'search_id': result['search_id'], 'helpful': False}).json()
    assert saved['search']['items'] == [] and saved['comment'] == ''


def test_filter_counts_and_pagination(feedback_client):
    client, _, _ = feedback_client
    for helpful in [False, True, False]:
        result = search(client)
        assert client.post('/api/feedback', json={'search_id': result['search_id'], 'helpful': helpful}).status_code == 200
    data = client.get('/api/feedback', params={'helpful': False, 'limit': 1, 'offset': 1}).json()
    assert data['total'] == 2 and len(data['items']) == 1
    assert data['items'][0]['helpful'] is False
    assert data['stats'] == {'total': 3, 'helpful': 1, 'unhelpful': 2}
    assert client.get('/api/feedback', params={'helpful': True}).json()['total'] == 1
    assert client.get('/api/feedback', params={'offset': 20}).json()['items'] == []
    for params in [{'limit': 0}, {'limit': 101}, {'offset': -1}, {'helpful': 'unknown'}]:
        assert client.get('/api/feedback', params=params).status_code == 422


def test_snapshot_survives_document_edit_and_feedback_survives_restart(feedback_client):
    client, _, path = feedback_client
    result = search(client)
    before = result['items'][0]
    source = client.get('/api/documents/' + before['document_id']).json()
    client.put('/api/documents/' + source['id'], json={**{k: source[k] for k in payload()},
                                                      'title': '后续更新过的标题', 'expected_version': source['version']})
    saved = client.post('/api/feedback', json={'search_id': result['search_id'], 'helpful': False}).json()
    assert saved['search']['items'][0] == before
    reopened = create_app(path, KNOWLEDGE, FakeEmbedding())
    with TestClient(reopened) as again:
        assert again.get('/api/feedback').json()['items'][0] == saved


def test_storage_failures_return_errors_and_evaluation_does_not_collect_feedback(feedback_client, monkeypatch):
    client, app, _ = feedback_client
    result = search(client)
    with app.state.store.connect() as db:
        before = db.execute('SELECT count(*) AS n FROM search_runs').fetchone()['n']
    assert client.post('/api/evaluation/run', json={'mode': 'compare'}).status_code == 200
    with app.state.store.connect() as db:
        assert db.execute('SELECT count(*) AS n FROM search_runs').fetchone()['n'] == before

    def broken(*args):
        raise RuntimeError('模拟存储故障')

    monkeypatch.setattr(app.state.feedback, 'save', broken)
    response = client.post('/api/feedback', json={'search_id': result['search_id'], 'helpful': False})
    assert response.status_code == 503 and 'id' not in response.json()
    monkeypatch.setattr(app.state.feedback, 'list', broken)
    assert client.get('/api/feedback').status_code == 503
