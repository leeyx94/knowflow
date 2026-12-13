"""可重建的派生索引；只检索当前版本的已发布文档。"""
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from time import perf_counter

from .chunking import CHUNK_VERSION, chunk_document
from .embedding import LocalEmbedding
from .store import now

log = logging.getLogger(__name__)


def vector_literal(vector):
    return '[' + ','.join(str(float(x)) for x in vector) + ']'


class Retrieval:
    def __init__(self, store, embedder=None):
        self.store = store
        self.embedder = embedder or LocalEmbedding()
        self.postgres = getattr(store, 'dialect', '') == 'postgresql'
        self.lock = Lock()
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.state = 'idle'
        self.error = ''

    def initialize(self):
        with self.store.connect() as db:
            if self.postgres:
                db.execute('CREATE EXTENSION IF NOT EXISTS vector')
            vector_type = f'vector({self.embedder.dimensions})' if self.postgres else 'TEXT'
            db.execute(f'''CREATE TABLE IF NOT EXISTS chunks (
                id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id),
                version INTEGER NOT NULL, ordinal INTEGER NOT NULL, heading TEXT NOT NULL,
                text TEXT NOT NULL, start INTEGER NOT NULL, "end" INTEGER NOT NULL,
                embedding {vector_type} NOT NULL)''')
            db.execute('''CREATE TABLE IF NOT EXISTS retrieval_meta (
                id INTEGER PRIMARY KEY, model TEXT NOT NULL, chunk_version TEXT NOT NULL,
                built_at TEXT NOT NULL)''')

    def status(self):
        with self.store.connect() as db:
            meta = db.execute('SELECT * FROM retrieval_meta WHERE id=1').fetchone()
            rows = db.execute('SELECT DISTINCT document_id, version FROM chunks').fetchall()
        versions = {row['document_id']: row['version'] for row in rows}
        docs = self.store.list(status='published')
        compatible = bool(meta and meta['model'] == self.embedder.name and meta['chunk_version'] == CHUNK_VERSION)
        current = sum(versions.get(doc['id']) == doc['version'] for doc in docs) if compatible else 0
        with self.lock:
            state, error = self.state, self.error
        return {'state': state, 'error': error, 'model': self.embedder.name,
                'dimensions': self.embedder.dimensions, 'storage': 'PostgreSQL / pgvector' if self.postgres else 'SQLite（测试模式）',
                'published_documents': len(docs), 'indexed_documents': current,
                'pending_documents': len(docs) - current, 'chunks': len(self.current_chunks()),
                'built_at': meta['built_at'] if meta else None, 'compatible': compatible}

    def start(self):
        with self.lock:
            if self.state == 'building':
                return False
            self.state, self.error = 'building', ''
        self.pool.submit(self._build)
        return True

    def _build(self):
        try:
            chunks = [chunk for doc in self.store.list(status='published') for chunk in chunk_document(doc)]
            texts = [f"{self.store.get(c['document_id'])['title']}\n{c['heading']}\n{c['text']}" for c in chunks]
            embeddings = self.embedder.documents(texts) if texts else []
            if len(embeddings) != len(chunks):
                raise ValueError('模型返回数量与片段数量不一致')
            # 全部生成成功后，在一个事务内切换；中途失败保留上次索引。
            with self.store.connect() as db:
                db.execute('DELETE FROM chunks')
                for chunk, vector in zip(chunks, embeddings):
                    if len(vector) != self.embedder.dimensions:
                        raise ValueError('向量维度不匹配')
                    db.execute('INSERT INTO chunks VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
                               tuple(chunk[k] for k in ['id', 'document_id', 'version', 'ordinal', 'heading', 'text', 'start', 'end']) + (vector_literal(vector),))
                db.execute('DELETE FROM retrieval_meta')
                db.execute('INSERT INTO retrieval_meta VALUES (?, ?, ?, ?)', (1, self.embedder.name, CHUNK_VERSION, now()))
            with self.lock:
                self.state = 'ready'
        except Exception:
            log.exception('建立知识索引失败')
            with self.lock:
                self.state = 'failed'
                self.error = '索引未完成，请先运行 ./scripts/prepare-model.sh 下载模型，再重试。原文和上次成功索引已保留；详细原因见后端日志。'

    def current_chunks(self, document_id=''):
        with self.store.connect() as db:
            meta = db.execute('SELECT * FROM retrieval_meta WHERE id=1').fetchone()
            if not meta or meta['model'] != self.embedder.name or meta['chunk_version'] != CHUNK_VERSION:
                return []
            sql = '''SELECT c.id, c.document_id, c.version, c.ordinal, c.heading, c.text,
                     c.start, c."end", d.title, d.category FROM chunks c JOIN documents d
                     ON c.document_id=d.id AND c.version=d.version WHERE d.status='published' '''
            args = ()
            if document_id:
                sql += ' AND d.id=?'
                args = (document_id,)
            return [dict(row) for row in db.execute(sql + ' ORDER BY c.document_id, c.ordinal', args).fetchall()]

    def search(self, query, top_k, category):
        started = perf_counter()
        if not self.status()['compatible']:
            raise LookupError('请先建立检索索引')
        vector = self.embedder.query(query)
        # 小知识库用精确余弦检索；规模增长后再增加 HNSW，避免过早引入近似误差。
        if self.postgres:
            sql = '''SELECT c.id, c.document_id, c.version, c.ordinal, c.heading, c.text,
                     c.start, c."end", d.title, d.category,
                     1 - (c.embedding <=> ?::vector) AS score FROM chunks c JOIN documents d
                     ON c.document_id=d.id AND c.version=d.version WHERE d.status='published' '''
            args = [vector_literal(vector)]
            if category:
                sql += ' AND d.category=?'
                args.append(category)
            args.append(top_k)
            with self.store.connect() as db:
                results = [dict(row) for row in db.execute(sql + ' ORDER BY score DESC, c.id LIMIT ?', args).fetchall()]
        else:
            import numpy as np
            rows = self.current_chunks()
            with self.store.connect() as db:
                vectors = {row['id']: json.loads(row['embedding']) for row in db.execute('SELECT id, embedding FROM chunks')}
            for row in rows:
                a, b = np.array(vectors[row['id']]), np.array(vector)
                row['score'] = float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))
            results = sorted((r for r in rows if not category or r['category'] == category), key=lambda r: (-r['score'], r['id']))[:top_k]
        return {'query': query, 'items': results, 'model': self.embedder.name,
                'elapsed_ms': round((perf_counter() - started) * 1000),
                'notice': '相似度仅用于排序，不代表答案正确率。资料可能不覆盖问题，请核对原文。'}

    def close(self):
        self.pool.shutdown(wait=True)
