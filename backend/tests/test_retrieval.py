import time
from pathlib import Path
from threading import Event

import pytest
from fastapi.testclient import TestClient

from app.chunking import chunk_document
from app.main import create_app
from test_api import KNOWLEDGE, payload


class FakeEmbedding:
    """只验证检索的业务边界；真实中文模型质量另用开发题运行，不冒充语义测试。"""
    name = 'test-embedding-v1'
    dimensions = 3
    fail = False
    gate = None

    def documents(self, texts):
        if self.gate:
            self.gate.wait(5)
        if self.fail:
            raise RuntimeError('模拟生成失败')
        return [[1., 0., 0.] for _ in texts]

    def query(self, text):
        return [1., 0., 0.]


def wait_index(client):
    for _ in range(100):
        value = client.get('/api/retrieval/status').json()
        if value['state'] != 'building':
            return value
        time.sleep(.02)
    raise AssertionError('索引未结束')


@pytest.fixture
def retrieval_client(tmp_path):
    model = FakeEmbedding()
    app = create_app(tmp_path / 'retrieval.db', KNOWLEDGE, model)
    with TestClient(app) as client:
        yield client, model


def test_chunk_offsets_cover_long_text_and_preserve_sections():
    text = '简介\n\n## 第一节\n' + '很长的内容。' * 160 + '\n\n## 第二节\n结束。'
    chunks = chunk_document({'id': 'doc', 'version': 3, 'content': text})
    assert len(chunks) > 4
    assert all(text[c['start']:c['end']] == c['text'] for c in chunks)
    assert all(len(c['text']) <= 360 for c in chunks)
    assert any(c['heading'] == '第二节' for c in chunks)
    assert len({c['id'] for c in chunks}) == len(chunks)
    covered = set()
    for c in chunks:
        covered.update(range(c['start'], c['end']))
    assert all(i in covered for i, char in enumerate(text) if not char.isspace())


def test_index_is_required_and_input_is_bounded(retrieval_client):
    client, _ = retrieval_client
    assert client.post('/api/retrieval/search', json={'query': '测试'}).status_code == 409
    for data in [{'query': '   '}, {'query': '问'}, {'query': '问题', 'top_k': 11}, {'query': '问题', 'top_k': 0}, {'query': 'x' * 301}]:
        assert client.post('/api/retrieval/search', json=data).status_code == 422


def test_only_current_published_versions_are_retrieved(retrieval_client):
    client, _ = retrieval_client
    doc = client.post('/api/documents', json=payload(status='draft')).json()
    assert client.post('/api/retrieval/index').status_code == 202
    status = wait_index(client)
    assert status['state'] == 'ready' and status['indexed_documents'] == 10
    assert client.get('/api/documents/' + doc['id'] + '/chunks').json()['items'] == []
    chunks = client.get('/api/documents/kb-001/chunks').json()['items']
    source = client.get('/api/documents/kb-001').json()
    assert all(source['content'][c['start']:c['end']] == c['text'] for c in chunks)
    update = {k: source[k] for k in payload()}
    update['expected_version'] = source['version']
    update['title'] = '修改后不能返回旧片段'
    assert client.put('/api/documents/kb-001', json=update).status_code == 200
    assert client.get('/api/documents/kb-001/chunks').json()['items'] == []
    assert client.get('/api/retrieval/status').json()['pending_documents'] == 1
    hits = client.post('/api/retrieval/search', json={'query': '测试', 'top_k': 10, 'category': '账号权限'}).json()['items']
    assert all(h['category'] == '账号权限' and h['document_id'] != 'kb-001' for h in hits)
    assert client.post('/api/retrieval/index').status_code == 202
    assert wait_index(client)['pending_documents'] == 0
    assert all(c['version'] == 2 for c in client.get('/api/documents/kb-001/chunks').json()['items'])
    update['expected_version'] = 2
    update['status'] = 'archived'
    client.put('/api/documents/kb-001', json=update)
    assert client.get('/api/documents/kb-001/chunks').json()['items'] == []


def test_failed_rebuild_retains_old_index_and_prevents_duplicate_jobs(retrieval_client):
    client, model = retrieval_client
    client.post('/api/retrieval/index')
    before = wait_index(client)
    model.gate, model.fail = Event(), True
    assert client.post('/api/retrieval/index').status_code == 202
    assert client.post('/api/retrieval/index').status_code == 409
    model.gate.set()
    after = wait_index(client)
    assert after['state'] == 'failed' and after['error']
    assert after['chunks'] == before['chunks'] and after['built_at'] == before['built_at']
    assert client.post('/api/retrieval/search', json={'query': '测试'}).status_code == 200
    model.fail = False
    client.post('/api/retrieval/index')
    assert wait_index(client)['state'] == 'ready'
