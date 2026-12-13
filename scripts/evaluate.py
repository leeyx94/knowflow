"""对公开开发题做可复现的检索评测；不将检索命中率当作回答正确率。"""
import argparse
import json
import urllib.request
from pathlib import Path

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--base-url', default='http://127.0.0.1:8000')
parser.add_argument('--output', type=Path, default=root / 'docs/检索评测结果.json')
args = parser.parse_args()
questions = json.loads((root / 'docs/下一周验收题.json').read_text())
results = []
for q in questions:
    request = urllib.request.Request(args.base_url + '/api/retrieval/search',
        data=json.dumps({'query': q['question'], 'top_k': 5}).encode(),
        headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(request) as response:
        data = json.load(response)
    ids = [item['document_id'] for item in data['items']]
    expected = q['expected_document_ids']
    # q14 涉及密钥访问、q15 涉及追问，不属于本周的单纯检索质量指标。
    measurable = q['id'] not in ['q13', 'q14', 'q15']
    results.append({'id': q['id'], 'question': q['question'],
                    'expected_document_ids': expected,
                    'retrieved_document_ids': ids,
                    'top1_hit': bool(expected and ids and ids[0] in expected) if measurable else None,
                    'top5_hit': bool(set(expected) & set(ids)) if measurable else None,
                    'max_similarity': round(data['items'][0]['score'], 4) if ids else None,
                    'elapsed_ms': data['elapsed_ms']})
scored = [r for r in results if r['top5_hit'] is not None]
report = {'dataset': '公开开发题，非独立测试集；仅模拟资料，非生产效果',
          'model': data['model'], 'questions_scored': len(scored),
          'top1_document_hit_rate': sum(r['top1_hit'] for r in scored) / len(scored),
          'top5_document_hit_rate': sum(r['top5_hit'] for r in scored) / len(scored),
          'limitations': '按片段排序后判断命中文档，未评价证据完整性；未知问题也会返回近邻，尚无拒答与回答生成。q13–15 仅展示结果，不计入命中指标。',
          'results': results}
args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
print(json.dumps({k: v for k, v in report.items() if k != 'results'}, ensure_ascii=False))
