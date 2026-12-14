"""第一周的持久化边界：SQL 和文件导入集中在这里，接口层不拼接 SQL。"""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .models import DocumentInput, DocumentUpdate


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


class Store:
    def __init__(self, db_path: Path):
        self.db_path = db_path

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.db_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute('PRAGMA foreign_keys = ON')
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self, knowledge_dir: Path):
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, summary TEXT NOT NULL,
                category TEXT NOT NULL, tags TEXT NOT NULL, content TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('published', 'draft', 'archived')),
                version INTEGER NOT NULL, source TEXT NOT NULL,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            )''')
        self.seed(knowledge_dir)

    def seed(self, knowledge_dir: Path):
        manifest = json.loads((knowledge_dir / 'manifest.json').read_text('utf-8'))
        timestamp = now()
        with self.connect() as db:
            for entry in manifest:
                content = (knowledge_dir / entry['file']).read_text('utf-8')
                value = DocumentInput(**{key: entry[key] for key in
                    ['title', 'summary', 'category', 'tags']}, content=content)
                db.execute('''INSERT OR IGNORE INTO documents
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''', (
                    entry['id'], value.title, value.summary, value.category,
                    json.dumps(value.tags, ensure_ascii=False), value.content,
                    value.status, 1, '模拟知识文档', timestamp, timestamp))

    @staticmethod
    def decode(row):
        if row is None:
            return None
        value = dict(row)
        value['tags'] = json.loads(value['tags'])
        return value

    def get(self, document_id: str):
        with self.connect() as db:
            return self.decode(db.execute('SELECT * FROM documents WHERE id = ?',
                                          (document_id,)).fetchone())

    def list(self, query: str = '', category: str = '', status: str | None = None):
        clauses, args = [], []
        if query:
            # LIKE 的通配符也按普通字符查找；参数绑定避免把用户输入当 SQL。
            escaped = query.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
            clauses.append("(title LIKE ? ESCAPE '\\' OR summary LIKE ? ESCAPE '\\' OR content LIKE ? ESCAPE '\\')")
            args.extend([f'%{escaped}%'] * 3)
        if category:
            clauses.append('category = ?')
            args.append(category)
        if status:
            clauses.append('status = ?')
            args.append(status)
        where = ' WHERE ' + ' AND '.join(clauses) if clauses else ''
        with self.connect() as db:
            rows = db.execute('SELECT * FROM documents' + where +
                              ' ORDER BY updated_at DESC, id ASC', args).fetchall()
        return [self.decode(row) for row in rows]

    def create(self, value: DocumentInput):
        document_id, timestamp = uuid4().hex, now()
        with self.connect() as db:
            db.execute('INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)', (
                document_id, value.title, value.summary, value.category,
                json.dumps(value.tags, ensure_ascii=False), value.content,
                value.status, 1, '手动创建', timestamp, timestamp))
        return self.get(document_id)

    def update(self, document_id: str, value: DocumentUpdate):
        with self.connect() as db:
            result = db.execute('''UPDATE documents SET title=?, summary=?, category=?,
                tags=?, content=?, status=?, version=version+1, updated_at=?
                WHERE id=? AND version=?''', (
                value.title, value.summary, value.category,
                json.dumps(value.tags, ensure_ascii=False), value.content,
                value.status, now(), document_id, value.expected_version))
            if not result.rowcount:
                exists = db.execute('SELECT id FROM documents WHERE id=?',
                                    (document_id,)).fetchone()
                return ('conflict' if exists else 'missing'), None
        return 'ok', self.get(document_id)

    def stats(self):
        with self.connect() as db:
            statuses = dict(db.execute('SELECT status, count(*) FROM documents GROUP BY status'))
            categories = [{'name': row[0], 'count': row[1]} for row in db.execute(
                'SELECT category, count(*) FROM documents GROUP BY category ORDER BY category')]
        return {key: statuses.get(key, 0) for key in ['published', 'draft', 'archived']} | {
            'total': sum(statuses.values()), 'categories': categories}
