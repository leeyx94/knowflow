"""小知识库的 BM25 词面检索与 RRF 排名融合，不依赖外部分词服务。"""
import math
import re
import unicodedata
from collections import Counter

TOKENIZER_VERSION = 'cjk-bigram-ascii-v1'
RRF_K = 60
CANDIDATE_LIMIT = 30


def tokenize(text):
    """中文按相邻两字切分；英文、数字和错误码按完整词切分，统一大小写。"""
    text = unicodedata.normalize('NFKC', text).casefold()
    tokens = []
    for match in re.finditer(r'[a-z0-9_]+|[\u3400-\u9fff]+', text):
        term = match.group()
        if '\u3400' <= term[0] <= '\u9fff':
            if len(term) > 1:
                tokens.extend(term[i:i + 2] for i in range(len(term) - 1))
            else:
                tokens.append(term)
        else:
            tokens.append(term)
    return tokens


def keyword_search(query, chunks, limit=CANDIDATE_LIMIT):
    """按片段计算 BM25；标题和小节各重复一次以提高权重。仅返回有词面匹配的片段。"""
    terms = sorted(set(tokenize(query)))
    if not chunks or not terms:
        return []
    counters = [Counter(tokenize(f"{c['title']} {c['title']} {c['heading']} {c['heading']} {c['text']}"))
                for c in chunks]
    lengths = [sum(counter.values()) for counter in counters]
    average = sum(lengths) / len(lengths)
    if not average:
        return []
    frequencies = {term: sum(term in counter for counter in counters) for term in terms}
    results = []
    for chunk, counter, length in zip(chunks, counters, lengths):
        score = 0.
        for term in terms:
            frequency = counter[term]
            if frequency:
                idf = math.log(1 + (len(chunks) - frequencies[term] + .5) / (frequencies[term] + .5))
                score += idf * frequency * 2.5 / (frequency + 1.5 * (.25 + .75 * length / average))
        if score > 0:
            results.append({**chunk, 'keyword_score': score})
    return sorted(results, key=lambda c: (-c['keyword_score'], c['id']))[:limit]


def reciprocal_rank_fusion(vector_hits, keyword_hits, top_k):
    """只融合排名，不相加余弦和 BM25 分数；同一片段只展示一次。"""
    fused = {}
    for source, hits in [('vector', vector_hits), ('keyword', keyword_hits)]:
        seen = set()
        for rank, hit in enumerate(hits, 1):
            if hit['id'] in seen:
                continue
            seen.add(hit['id'])
            item = fused.setdefault(hit['id'], {
                **{key: value for key, value in hit.items() if key not in ('score', 'keyword_score')},
                'score': 0., 'vector_rank': None, 'keyword_rank': None,
                'vector_score': None, 'keyword_score': None,
            })
            item['score'] += 1 / (RRF_K + rank)
            item[source + '_rank'] = rank
            item[source + '_score'] = hit['score'] if source == 'vector' else hit['keyword_score']
    return sorted(fused.values(), key=lambda c: (-c['score'], c['id']))[:top_k]
