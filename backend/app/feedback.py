"""把用户反馈绑定到服务端保存的搜索快照；不让客户端重写问题或检索结果。"""
import json
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from .store import now


class FeedbackInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    search_id: UUID
    helpful: StrictBool
    comment: str = Field(default='', max_length=1000)


class FeedbackStore:
    def __init__(self, store):
        self.store = store

    def initialize(self):
        with self.store.connect() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS search_runs (
                id TEXT PRIMARY KEY, result_json TEXT NOT NULL, created_at TEXT NOT NULL)''')
            db.execute('''CREATE TABLE IF NOT EXISTS search_feedback (
                id TEXT PRIMARY KEY, search_id TEXT NOT NULL UNIQUE REFERENCES search_runs(id),
                helpful INTEGER NOT NULL CHECK (helpful IN (0, 1)), comment TEXT NOT NULL,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL)''')
            db.execute('''CREATE INDEX IF NOT EXISTS feedback_rating_updated
                          ON search_feedback(helpful, updated_at)''')

    def capture_search(self, result, top_k, category):
        search_id = str(uuid4())
        # 保存实际返回的版本、片段、排序和分数；之后文档变化也不会改写历史依据。
        snapshot = {**result, 'top_k': top_k, 'category': category}
        with self.store.connect() as db:
            db.execute('INSERT INTO search_runs VALUES (?, ?, ?)',
                       (search_id, json.dumps(snapshot, ensure_ascii=False), now()))
        return {**result, 'search_id': search_id}

    @staticmethod
    def decode(row):
        record = dict(row)
        record['helpful'] = bool(record['helpful'])
        record['search'] = json.loads(record.pop('result_json'))
        return record

    def save(self, value: FeedbackInput):
        search_id, timestamp = str(value.search_id), now()
        with self.store.connect() as db:
            search = db.execute('SELECT result_json FROM search_runs WHERE id=?', (search_id,)).fetchone()
            if search is None:
                return None
            # 同一次搜索只有一条反馈。重复点击或网络重试不会制造重复记录，可修改评价。
            row = db.execute('''INSERT INTO search_feedback
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT (search_id) DO UPDATE SET
                helpful=excluded.helpful, comment=excluded.comment, updated_at=excluded.updated_at
                RETURNING *''', (str(uuid4()), search_id, int(value.helpful), value.comment,
                                 timestamp, timestamp)).fetchone()
            result = self.decode({**dict(row), 'result_json': search['result_json']})
        return result

    def list(self, helpful=None, limit=20, offset=0):
        where = ' WHERE f.helpful=?' if helpful is not None else ''
        args = [int(helpful)] if helpful is not None else []
        with self.store.connect() as db:
            counts = {row['helpful']: row['n'] for row in db.execute(
                'SELECT helpful, count(*) AS n FROM search_feedback GROUP BY helpful').fetchall()}
            total = counts.get(int(helpful), 0) if helpful is not None else sum(counts.values())
            rows = db.execute('''SELECT f.*, s.result_json FROM search_feedback f
                JOIN search_runs s ON s.id=f.search_id''' + where +
                ' ORDER BY f.updated_at DESC, f.id DESC LIMIT ? OFFSET ?', [*args, limit, offset]).fetchall()
        return {'items': [self.decode(row) for row in rows], 'total': total,
                'stats': {'total': sum(counts.values()), 'helpful': counts.get(1, 0),
                          'unhelpful': counts.get(0, 0)}, 'limit': limit, 'offset': offset}
