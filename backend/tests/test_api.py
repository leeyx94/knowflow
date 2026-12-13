from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

KNOWLEDGE = Path(__file__).resolve().parents[2] / 'knowledge'


@pytest.fixture
def app(tmp_path):
    return create_app(tmp_path / 'test.db', KNOWLEDGE)


@pytest.fixture
def client(app):
    with TestClient(app) as client:
        yield client


def payload(**changes):
    return {'title': '临时测试指南', 'summary': '验证文档创建、保存和重启后的持久化。',
            'category': '问题排查', 'tags': ['测试', '测试'],
            'content': '## 测试方法\n\n先创建一篇文档，再刷新页面，检查数据库保存的内容是否一致。',
            'status': 'published', **changes}


def test_seed_count_and_real_database_health(client):
    assert client.get('/api/health').json() == {
        'status': 'ok', 'storage': 'sqlite', 'ai_enabled': False}
    assert client.get('/api/documents').json()['total'] == 10
    stats = client.get('/api/stats').json()
    assert stats['published'] == 10
    assert sum(item['count'] for item in stats['categories']) == 10


def test_search_combines_filters_and_treats_sql_as_data(client):
    result = client.get('/api/documents', params={'q': 'ACCESS_DENIED', 'category': '账号权限'}).json()
    # kb-001 的关联文档也提及该错误码，全文搜索应一并返回。
    assert {item['id'] for item in result['items']} == {'kb-001', 'kb-002'}
    assert client.get('/api/documents', params={'q': "' OR 1=1 --"}).json()['total'] == 0
    assert client.get('/api/documents', params={'q': '%'}).json()['total'] == 0
    assert client.get('/api/documents', params={'status': 'invalid'}).status_code == 422


def test_create_update_archive_and_persist_across_restart(app):
    with TestClient(app) as client:
        response = client.post('/api/documents', json=payload())
        assert response.status_code == 201
        doc = response.json()
        assert doc['tags'] == ['测试']
        changed = client.put('/api/documents/' + doc['id'], json={**payload(status='archived'), 'expected_version': 1})
        assert changed.status_code == 200
        assert changed.json()['version'] == 2
        assert client.get('/api/documents', params={'status': 'archived'}).json()['total'] == 1
    # 重启 lifespan 后，初始化不会重复导入种子，也不会丢失新增文档。
    with TestClient(app) as client:
        assert client.get('/api/documents').json()['total'] == 11
        assert client.get('/api/documents/' + doc['id']).json()['status'] == 'archived'


def test_stale_editor_cannot_overwrite_newer_version(client):
    first = client.get('/api/documents/kb-001').json()
    update = {key: first[key] for key in payload()}
    update.update(title='已经修改的新标题', expected_version=first['version'])
    assert client.put('/api/documents/kb-001', json=update).status_code == 200
    update['title'] = '旧页面想覆盖的标题'
    assert client.put('/api/documents/kb-001', json=update).status_code == 409
    assert client.get('/api/documents/kb-001').json()['title'] == '已经修改的新标题'


def test_seed_never_overwrites_user_edits_on_restart(app):
    with TestClient(app) as client:
        edited = client.put('/api/documents/kb-001', json={**payload(title='保留用户编辑'), 'expected_version': 1})
        assert edited.status_code == 200
    with TestClient(app) as client:
        assert client.get('/api/documents/kb-001').json()['title'] == '保留用户编辑'
        assert client.get('/api/documents').json()['total'] == 10


@pytest.mark.parametrize('changes', [
    {'title': '   '}, {'content': '太短'}, {'tags': ['']}, {'tags': ['x'] * 9},
    {'status': 'unknown'}, {'category': 'x'}, {'summary': None},
])
def test_invalid_input_does_not_create_document(client, changes):
    assert client.post('/api/documents', json=payload(**changes)).status_code == 422
    assert client.get('/api/documents').json()['total'] == 10


def test_missing_documents(client):
    assert client.get('/api/documents/missing').status_code == 404
    assert client.put('/api/documents/missing', json={**payload(), 'expected_version': 1}).status_code == 404
