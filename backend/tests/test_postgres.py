"""真实 pgvector 集成测试，通过 TEST_DATABASE_URL 指向隔离的测试库。"""
import os
import sqlite3
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import make_conninfo

from app.main import create_app
from app.models import DocumentInput
from app.store import Store
from test_api import KNOWLEDGE, payload
from test_retrieval import FakeEmbedding, wait_index


@pytest.mark.skipif(not os.getenv('TEST_DATABASE_URL'), reason='需要显式配置测试 PostgreSQL')
def test_real_postgres_migration_crud_and_vector_transactions(tmp_path, monkeypatch):
    uri = os.environ['TEST_DATABASE_URL']
    schema = 'test_' + uuid4().hex
    with psycopg.connect(uri, autocommit=True) as db:
        db.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
    try:
        monkeypatch.setenv('DATABASE_URL', make_conninfo(uri, options=f'-c search_path={schema},public'))
        # 模拟第一周已有个人修改，迁移必须保留内容、版本与编号。
        old = Store(tmp_path / 'old.db')
        old.initialize(KNOWLEDGE)
        doc = old.create(DocumentInput(**payload()))
        model = FakeEmbedding()
        app = create_app(tmp_path / 'old.db', KNOWLEDGE, model, postgres=True)
        with TestClient(app) as client:
            assert client.get('/api/health').json()['storage'] == 'postgresql'
            assert client.get('/api/documents/' + doc['id']).json() == doc
            assert client.get('/api/documents').json()['total'] == 11
            assert client.get('/api/documents', params={'q': '%'}).json()['total'] == 0
            assert client.get('/api/documents', params={'q': 'ACCESS_DENIED'}).json()['total'] == 2
            update = {**payload(title='PostgreSQL 修改保留'), 'expected_version': 1}
            assert client.put('/api/documents/' + doc['id'], json=update).status_code == 200
            assert client.put('/api/documents/' + doc['id'], json=update).status_code == 409
            client.post('/api/retrieval/index')
            before = wait_index(client)
            assert before['state'] == 'ready' and before['indexed_documents'] == 11
            hits = client.post('/api/retrieval/search', json={'query': '测试', 'category': '问题排查'}).json()['items']
            assert hits and all(h['category'] == '问题排查' and abs(h['score'] - 1) < .00001 for h in hits)
            # 生成数量正确但维度错误：必须回滚 DELETE，保留原索引。
            model.dimensions = 4
            client.post('/api/retrieval/index')
            after = wait_index(client)
            assert after['state'] == 'failed' and after['chunks'] == before['chunks']
            model.dimensions = 3
            client.put('/api/documents/' + doc['id'], json={**payload(status='archived'), 'expected_version': 2})
            assert client.get('/api/documents/' + doc['id'] + '/chunks').json()['items'] == []
        assert (tmp_path / 'old.week1-backup.db').exists()
        with sqlite3.connect(tmp_path / 'old.db') as db:
            assert db.execute('SELECT version FROM documents WHERE id=?', (doc['id'],)).fetchone()[0] == 1
    finally:
        with psycopg.connect(uri, autocommit=True) as db:
            db.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))
