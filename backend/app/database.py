"""本地 PostgreSQL 生命周期与第一周 SQLite 的一次性迁移。"""
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from .store import Store


class Connection:
    def __init__(self, connection):
        self.connection = connection

    def execute(self, sql, args=()):
        ignore = 'INSERT OR IGNORE' in sql
        sql = sql.replace('INSERT OR IGNORE', 'INSERT').replace('?', '%s')
        if ignore:
            sql += ' ON CONFLICT DO NOTHING'
        return self.connection.execute(sql, args)


class PostgresStore(Store):
    dialect = 'postgresql'

    def __init__(self, db_path: Path):
        super().__init__(db_path)
        self.server = None
        self.uri = os.getenv('DATABASE_URL', '')

    @contextmanager
    def connect(self):
        with psycopg.connect(self.uri, row_factory=dict_row) as db:
            yield Connection(db)

    def initialize(self, knowledge_dir: Path):
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.uri:
            import pgembed
            self.server = pgembed.get_server(str(self.db_path.parent / 'postgres'), cleanup_mode='stop')
            self.uri = self.server.get_uri()
        # 先建表，再迁移已有数据，最后补入种子；旧 SQLite 文件不会被删除。
        with self.connect() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, summary TEXT NOT NULL,
                category TEXT NOT NULL, tags TEXT NOT NULL, content TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('published', 'draft', 'archived')),
                version INTEGER NOT NULL, source TEXT NOT NULL,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL)''')
            empty = db.execute('SELECT count(*) AS n FROM documents').fetchone()['n'] == 0
            if empty and self.db_path.exists():
                with sqlite3.connect(self.db_path) as source:
                    source.row_factory = sqlite3.Row
                    exists = source.execute("SELECT name FROM sqlite_master WHERE name='documents'").fetchone()
                    if exists:
                        with sqlite3.connect(self.db_path.with_suffix('.week1-backup.db')) as backup:
                            source.backup(backup)
                        for row in source.execute('SELECT * FROM documents'):
                            db.execute('INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING', tuple(row))
        self.seed(knowledge_dir)

    def stats(self):
        with self.connect() as db:
            statuses = {row['status']: row['n'] for row in db.execute('SELECT status, count(*) AS n FROM documents GROUP BY status')}
            categories = [{'name': row['category'], 'count': row['n']} for row in db.execute('SELECT category, count(*) AS n FROM documents GROUP BY category ORDER BY category')]
        return {key: statuses.get(key, 0) for key in ['published', 'draft', 'archived']} | {'total': sum(statuses.values()), 'categories': categories}
