"""查询和文档使用同一个本地模型；不上传文档，不调用付费 API。"""
from pathlib import Path
from threading import Lock

MODEL = 'BAAI/bge-small-zh-v1.5'
DIMENSIONS = 512
CACHE = Path(__file__).resolve().parents[1] / 'data/models'


class LocalEmbedding:
    name = MODEL
    dimensions = DIMENSIONS

    def __init__(self):
        self.model = None
        self.lock = Lock()

    def _load(self):
        if self.model is None:
            from fastembed import TextEmbedding
            self.model = TextEmbedding(model_name=MODEL, cache_dir=str(CACHE),
                                       local_files_only=True, threads=2)
        return self.model

    def documents(self, texts):
        with self.lock:
            return [vector.tolist() for vector in self._load().embed(texts, batch_size=16)]

    def query(self, text):
        with self.lock:
            return next(self._load().query_embed(text)).tolist()
