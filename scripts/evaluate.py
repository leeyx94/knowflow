"""通过与页面相同的接口导出公开开发题评测；不将命中率当作回答正确率。"""
import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser()
    parser.add_argument('--base-url', default='http://127.0.0.1:8000')
    parser.add_argument('--top-k', type=int, choices=range(1, 11), default=5)
    parser.add_argument('--mode', choices=['vector', 'hybrid', 'compare'], default='vector')
    parser.add_argument('--output', type=Path, default=root / 'docs/检索评测结果.json')
    args = parser.parse_args()
    request = urllib.request.Request(args.base_url.rstrip('/') + '/api/evaluation/run',
        data=json.dumps({'top_k': args.top_k, 'mode': args.mode}).encode(),
        headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            report = json.load(response)
    except urllib.error.HTTPError as error:
        try:
            detail = json.load(error).get('detail', str(error))
        except (ValueError, AttributeError):
            detail = str(error)
        print(f'评测失败：{detail}；未覆盖已有报告。', file=sys.stderr)
        return 1
    except (OSError, ValueError) as error:
        print(f'评测失败：{error}；请检查后端连接，未覆盖已有报告。', file=sys.stderr)
        return 1
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in report.items() if k != 'results'}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
