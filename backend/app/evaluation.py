"""公开开发题的检索评测。命中文档不等于证据完整，更不等于回答正确。"""
import json
from pathlib import Path
from threading import Lock
from time import perf_counter
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .store import now
from .keyword import CANDIDATE_LIMIT, RRF_K, TOKENIZER_VERSION

DATASET = Path(__file__).resolve().parents[2] / 'docs/下一周验收题.json'
DATASET_NAME = 'KnowFlow 公开开发题 v2（模拟资料，非独立测试集）'
LIMITATIONS = ('按原始片段排名判断是否命中任意一篇预期文档，不对文档去重后重新排序；'
               '命中不代表证据完整或回答正确。未覆盖、敏感信息和模糊问题仅供人工检查，'
               '不计算拒答成功率。尚未生成回答，不设置自动拒答阈值。')


class EvaluationQuestion(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    id: str = Field(min_length=1)
    question: str = Field(min_length=2, max_length=300)
    kind: Literal['retrieval', 'out_of_scope', 'sensitive', 'ambiguous']
    expected_document_ids: list[str]
    expected_points: list[str] = Field(default_factory=list)
    expected_behavior: str = ''

    @model_validator(mode='after')
    def validate_expectations(self):
        if self.kind == 'retrieval' and not self.expected_document_ids:
            raise ValueError('普通检索题必须注明预期文档')
        if len(set(self.expected_document_ids)) != len(self.expected_document_ids):
            raise ValueError('预期文档不能重复')
        return self


def load_questions():
    questions = [EvaluationQuestion.model_validate(q).model_dump()
                 for q in json.loads(DATASET.read_text(encoding='utf-8'))]
    if not questions or len({q['id'] for q in questions}) != len(questions):
        raise ValueError('评测题不能为空，题目编号不能重复')
    return questions


def summarize_results(results, top_k):
    scored = [row for row in results if row['status'] == 'scored']
    count = len(scored)
    return {
        'questions_total': len(results), 'questions_scored': count,
        'questions_manual': sum(row['status'] == 'manual' for row in results),
        'questions_invalid': sum(row['status'] == 'invalid' for row in results),
        'top1_hits': sum(row['top1_hit'] for row in scored),
        'topk_hits': sum(row['topk_hit'] for row in scored),
        'top1_document_hit_rate': sum(row['top1_hit'] for row in scored) / count if count else None,
        'topk_document_hit_rate': sum(row['topk_hit'] for row in scored) / count if count else None,
        'mrr_at_k': sum(1 / row['first_relevant_rank'] if row['first_relevant_rank'] else 0
                        for row in scored) / count if count else None,
        'top_k': top_k,
    }


def score_row(row, response):
    result = {**row, 'items': response['items'], 'elapsed_ms': response['elapsed_ms']}
    if row['status'] == 'scored':
        ranks = [i + 1 for i, hit in enumerate(result['items'])
                 if hit['document_id'] in row['expected_document_ids']]
        result.update(first_relevant_rank=ranks[0] if ranks else None,
                      top1_hit=bool(ranks and ranks[0] == 1), topk_hit=bool(ranks))
    return result


def compare_results(vector_rows, hybrid_rows, top_k):
    changes = []
    for vector, hybrid in zip(vector_rows, hybrid_rows):
        if vector['status'] != 'scored':
            continue
        before, after = vector['first_relevant_rank'], hybrid['first_relevant_rank']
        # 未命中按无穷大比较；区分排名变化与 Top-K 是否命中的变化。
        delta = (before or float('inf')) - (after or float('inf')) if before or after else 0
        changes.append({'id': hybrid['id'], 'question': hybrid['question'],
                        'vector_rank': before, 'hybrid_rank': after,
                        'vector_topk_hit': vector['topk_hit'], 'hybrid_topk_hit': hybrid['topk_hit'],
                        'change': 'improved' if delta > 0 else 'regressed' if delta < 0 else 'unchanged'})
    return {'vector': summarize_results(vector_rows, top_k), 'hybrid': summarize_results(hybrid_rows, top_k),
            'improved_topk': sum(not c['vector_topk_hit'] and c['hybrid_topk_hit'] for c in changes),
            'regressed_topk': sum(c['vector_topk_hit'] and not c['hybrid_topk_hit'] for c in changes),
            'improved_rank': sum(c['change'] == 'improved' for c in changes),
            'regressed_rank': sum(c['change'] == 'regressed' for c in changes), 'changes': changes}


class Evaluation:
    def __init__(self, retrieval, store):
        self.retrieval, self.store = retrieval, store
        self.lock = Lock()

    def dataset(self):
        return {'name': DATASET_NAME, 'questions': load_questions(), 'limitations': LIMITATIONS}

    def _snapshot(self):
        status = self.retrieval.status()
        if status['state'] == 'building':
            raise LookupError('索引正在更新，请完成后再运行评测')
        if not status['compatible']:
            raise LookupError('请先到“检索验证”建立索引')
        if status['pending_documents']:
            raise LookupError('有文档尚未建立当前版本索引，请先到“检索验证”更新索引')
        docs = self.store.list()
        return status, docs, (status['built_at'], status['model'],
                             sorted((d['id'], d['version'], d['status']) for d in docs))

    def run(self, top_k, mode='vector'):
        if mode not in ('vector', 'hybrid', 'compare'):
            raise ValueError('不支持的评测方式')
        if not self.lock.acquire(blocking=False):
            raise LookupError('评测正在运行，请稍候再试')
        try:
            started = perf_counter()
            status, docs, snapshot = self._snapshot()
            documents = {d['id']: d for d in docs}
            results = []
            baseline_rows = []
            for question in load_questions():
                missing = [doc_id for doc_id in question['expected_document_ids']
                           if doc_id not in documents or documents[doc_id]['status'] != 'published']
                # 被删除或取消发布的预期资料不能悄悄算成检索错误，也不能静默提高命中率。
                row_status = 'invalid' if missing else 'scored' if question['kind'] == 'retrieval' else 'manual'
                row = {**question, 'status': row_status, 'unavailable_document_ids': missing,
                       'expected_documents': [{'id': doc_id, 'title': documents[doc_id]['title']
                                               if doc_id in documents else '文档不存在'}
                                              for doc_id in question['expected_document_ids']],
                       'items': [], 'elapsed_ms': None, 'top1_hit': None,
                       'topk_hit': None, 'first_relevant_rank': None}
                if row_status != 'invalid':
                    if mode == 'compare':
                        responses = self.retrieval.compare(question['question'], top_k, '')
                        baseline = score_row(row, responses['vector'])
                        row = score_row(row, responses['hybrid'])
                    else:
                        response = (self.retrieval.search(question['question'], top_k, '') if mode == 'vector'
                                    else self.retrieval.search(question['question'], top_k, '', mode))
                        row = score_row(row, response)
                elif mode == 'compare':
                    baseline = dict(row)
                if mode == 'compare':
                    baseline_rows.append(baseline)
                    row['baseline'] = {key: baseline[key] for key in (
                        'items', 'elapsed_ms', 'top1_hit', 'topk_hit', 'first_relevant_rank')}
                results.append(row)
            if self._snapshot()[2] != snapshot:
                raise LookupError('评测期间文档或索引发生变化，请重新运行，避免混用不同版本的结果')
            return {
                'dataset': DATASET_NAME, 'generated_at': now(),
                'mode': mode, 'result_mode': 'hybrid' if mode == 'compare' else mode,
                'configuration': {'candidate_limit': CANDIDATE_LIMIT, 'rrf_k': RRF_K,
                                  'tokenizer': TOKENIZER_VERSION} if mode != 'vector' else {},
                'model': status['model'], 'index_built_at': status['built_at'],
                'indexed_documents': status['indexed_documents'], 'chunks': status['chunks'],
                'document_versions': {d['id']: d['version'] for d in docs if d['status'] == 'published'},
                'limitations': LIMITATIONS, **summarize_results(results, top_k),
                'total_elapsed_ms': round((perf_counter() - started) * 1000), 'results': results,
                'comparison': compare_results(baseline_rows, results, top_k) if mode == 'compare' else None,
            }
        finally:
            self.lock.release()
