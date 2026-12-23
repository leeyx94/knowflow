"""本地联合排查：引用知识片段、解析粘贴日志、查询固定的只读模拟接口。"""
import json
import re
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from .answer import build_answer
from .chunking import chunk_document
from .keyword import keyword_search
from .store import now

IDENTIFIER = r'^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,79}$'

EXAMPLES = [
    {'name': '发布超时，但业务已成功', 'question': '发布返回 504，可以直接重新发布吗？',
     'environment': 'test', 'service': 'release-api', 'request_id': 'req-demo-timeout',
     'logs': '\n'.join([
         'timestamp=2026-12-22T10:00:00+08:00 environment=test service=release-api request_id=req-demo-timeout level=INFO message="开始处理发布请求"',
         'timestamp=2026-12-22T10:00:30+08:00 environment=test service=release-api request_id=req-demo-timeout level=ERROR status_code=504 error_code=UPSTREAM_TIMEOUT message="网关等待上游响应超时"',
     ])},
    {'name': '发布权限被拒绝', 'question': '发布接口返回 403，该核对哪些权限？',
     'environment': 'test', 'service': 'release-api', 'request_id': 'req-demo-denied',
     'logs': json.dumps({'timestamp': '2026-12-22T10:10:00+08:00', 'environment': 'test',
                         'service': 'release-api', 'request_id': 'req-demo-denied', 'level': 'ERROR',
                         'status_code': 403, 'error_code': 'ACCESS_DENIED', 'message': '发布权限校验未通过'}, ensure_ascii=False)},
    {'name': '请求受到限流', 'question': '接口返回 429，应如何控制重试？',
     'environment': 'test', 'service': 'release-api', 'request_id': 'req-demo-rate',
     'logs': 'timestamp=2026-12-22T10:20:00+08:00 environment=test service=release-api request_id=req-demo-rate level=WARN status_code=429 error_code=RATE_LIMITED message="请求频率超过限制"'},
]


class InvestigationInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    question: str = Field(min_length=2, max_length=300)
    logs: str = Field(default='', max_length=50_000)
    environment: Literal['test', 'production'] = 'test'
    service: str = Field(default='release-api', pattern=IDENTIFIER)
    request_id: str = Field(default='', pattern=r'^$|'+IDENTIFIER)


def redact(text):
    """只覆盖常见形式，不宣称可替代用户对日志进行脱敏。"""
    text = re.sub(r'''(?ix)\b(authorization|access_token|api_key|password|secret|token)
        (["']?\s*[:=]\s*)(?:"[^"]*"|'[^']*'|(?:Bearer\s+)?[^\s,;]+)''',
        lambda m: m[1] + '=[已隐藏]', str(text))
    text = re.sub(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b', '[邮箱已隐藏]', text)
    return re.sub(r'(?<!\d)1[3-9]\d{9}(?!\d)', '[手机号已隐藏]', text)


def parse_logs(text, environment, service, request_id):
    rows, unparsed, unscoped, excluded = [], 0, 0, 0
    lines = text.splitlines()
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            data = json.loads(line)
        except ValueError:
            pairs = re.findall(r'''([A-Za-z_][\w]*)=("[^"]*"|'[^']*'|[^\s]+)''', line)
            data = {key: value.strip('"\'') for key, value in pairs}
        if not isinstance(data, dict) or not any(k in data for k in ('message', 'msg', 'status', 'status_code', 'error_code', 'level')):
            unparsed += 1
            continue
        env, svc = str(data.get('environment', data.get('env', ''))), str(data.get('service', ''))
        rid = str(data.get('request_id', ''))
        if not env or not svc:
            unscoped += 1
            continue
        if env != environment or svc != service or (request_id and rid != request_id):
            excluded += 1
            continue
        code = str(data.get('status_code', data.get('status', '')))
        rows.append({
            'id': f'L{number}', 'line': number,
            'timestamp': redact(str(data.get('timestamp', data.get('time', ''))))[:80],
            'environment': env, 'service': svc,
            'request_id': rid if re.fullmatch(IDENTIFIER, rid) else '',
            'level': redact(str(data.get('level', 'UNKNOWN')))[:20],
            'status_code': int(code) if re.fullmatch(r'[1-5]\d\d', code) else None,
            'error_code': redact(str(data.get('error_code', '')))[:80],
            'message': redact(str(data.get('message', data.get('msg', ''))))[:1500],
        })
    return {'items': rows, 'total_lines': len(lines), 'unparsed_lines': unparsed,
            'unscoped_lines': unscoped, 'excluded_lines': excluded}


class DemoAPI:
    """固定数据的查询适配器；没有网络访问，也不提供任何写操作。"""
    records = {
        'req-demo-timeout': {'request_state': 'succeeded', 'gateway_status': 504,
                             'deployment_id': 'deploy-demo-001', 'deployment_state': 'succeeded'},
        'req-demo-denied': {'request_state': 'failed', 'gateway_status': 403,
                            'deployment_id': None, 'deployment_state': None},
        'req-demo-rate': {'request_state': 'rejected', 'gateway_status': 429,
                          'deployment_id': None, 'deployment_state': None},
    }

    def request(self, environment, service, request_id):
        record = self.records.get(request_id) if environment == 'test' and service == 'release-api' else None
        return ({'environment': environment, 'service': service, 'request_id': request_id,
                 'state': record['request_state'], 'gateway_status': record['gateway_status'],
                 'deployment_id': record['deployment_id']} if record else None)

    def deployment(self, environment, service, deployment_id):
        if environment == 'test' and service == 'release-api':
            for record in self.records.values():
                if deployment_id and record['deployment_id'] == deployment_id:
                    return {'environment': environment, 'service': service,
                            'deployment_id': deployment_id, 'state': record['deployment_state']}
        return None

    def query(self, environment, service, request_id):
        record = self.request(environment, service, request_id)
        if record is None:
            return {'status': 'not_found', 'items': [], 'notice': '模拟接口未找到这组环境、服务和请求编号；不能据此认定请求未执行。'}
        items = [{'id': 'A1', 'operation': f'GET /api/demo/requests/{request_id}', 'data': record}]
        if record['deployment_id']:
            items.append({'id': 'A2', 'operation': f"GET /api/demo/deployments/{record['deployment_id']}",
                          'data': self.deployment(environment, service, record['deployment_id'])})
        return {'status': 'found', 'items': items, 'notice': '固定模拟数据，用于练习状态核对，不代表真实系统当前状态。'}


class Investigation:
    def __init__(self, retrieval, store, api=None):
        self.retrieval, self.store = retrieval, store
        self.api = api or DemoAPI()

    def knowledge(self, query):
        try:
            response = self.retrieval.search(query, 5, '', 'hybrid')
            return {'status': 'ok', 'mode': 'hybrid', 'items': response['items'],
                    'notice': '混合检索候选片段，请核对内容是否适用。'}
        except Exception:
            # 即使还没下载模型或建立索引，本地演示也能检索当前已发布资料。
            try:
                chunks = [{**chunk, 'title': doc['title'], 'category': doc['category']}
                          for doc in self.store.list(status='published') for chunk in chunk_document(doc)]
                hits = keyword_search(query, chunks, 5)
                return {'status': 'ok', 'mode': 'keyword_fallback', 'items': hits,
                        'notice': '混合检索暂不可用，已改用当前已发布文档的 BM25 关键词检索。可在“检索验证”检查模型与索引。'}
            except Exception:
                return {'status': 'unavailable', 'mode': 'none', 'items': [],
                        'notice': '知识库暂不可用；日志和模拟接口查询仍可查看，请恢复知识库后重试。'}

    def run(self, value):
        logs = parse_logs(value.logs, value.environment, value.service, value.request_id)
        ids = sorted({r['request_id'] for r in logs['items'] if r['request_id']})
        request_id = value.request_id or (ids[0] if len(ids) == 1 else '')
        # 未选定唯一请求时不自动拼接不同请求的证据或调用接口。
        related = [r for r in logs['items'] if request_id and r['request_id'] == request_id]
        warnings = []
        if logs['unparsed_lines']:
            warnings.append(f"{logs['unparsed_lines']} 行无法识别；支持逐行 JSON 或 key=value 日志。")
        if logs['unscoped_lines']:
            warnings.append(f"{logs['unscoped_lines']} 行缺少环境或服务，未纳入关联。请补充 environment 和 service。")
        if logs['excluded_lines']:
            warnings.append(f"{logs['excluded_lines']} 行不符合所选环境、服务或请求编号，已排除。")
        if not request_id:
            warnings.append('请填写请求编号。' if not ids else '发现多个请求编号，请选择其中一个再排查，避免混合不同请求。')
        if not related:
            warnings.append('没有与本次请求匹配的有效日志；接口记录不能替代日志证据。')
        signals = ' '.join(dict.fromkeys(str(r['status_code'] or r['error_code']) for r in related))
        knowledge = self.knowledge((redact(value.question) + ' ' + signals)[:300])
        knowledge['items'] = [{**item, 'evidence_id': f'K{i}'} for i, item in enumerate(knowledge['items'], 1)]
        try:
            api = self.api.query(value.environment, value.service, request_id) if request_id else {
                'status': 'needs_input', 'items': [], 'notice': '确定唯一请求编号后才能查询模拟接口。'}
        except Exception:
            api = {'status': 'unavailable', 'items': [], 'notice': '模拟接口查询失败，请重试；本次未获得接口状态证据。'}
        findings = []
        for code, title in [(403, '日志出现权限拒绝'), (429, '日志出现限流'), (504, '日志出现网关超时')]:
            hits = [r['id'] for r in related if r['status_code'] == code]
            references = [k['evidence_id'] for k in knowledge['items'] if str(code) in k['text']]
            if hits:
                findings.append({'title': title, 'detail': f'匹配请求的日志中记录了 HTTP {code}，尚不能单凭状态码确定根因。'
                                 + ('可对照引用的知识片段，人工核对适用条件。' if references else ''),
                                 'evidence_ids': [*hits, *references]})
        timeout = [r['id'] for r in related if r['status_code'] == 504]
        states = [a for a in api['items'] if a['data'].get('request_id') == request_id]
        if timeout and states and states[0]['data']['state'] == 'succeeded':
            findings.append({'title': '网关超时，但模拟业务记录已成功',
                             'detail': '这组模拟证据表明“收到 504”与“业务失败”并不等价。继续核对业务编号和状态，避免重复提交。',
                             'evidence_ids': [*timeout, states[0]['id']]})
        if not findings:
            findings.append({'title': '现有证据不足以归纳故障', 'detail': '请核对请求编号、环境、服务和日志内容，再对照知识库候选片段。', 'evidence_ids': []})
        context = {'environment': value.environment, 'service': value.service, 'request_id': request_id}
        answer = build_answer(context, logs, knowledge, api)
        return {'answer': answer, 'id': str(uuid4()), 'generated_at': now(), 'mode': 'local_demo',
                'question': redact(value.question), 'context': {'environment': value.environment,
                'service': value.service, 'request_id': request_id}, 'candidate_request_ids': ids,
                'knowledge': knowledge, 'logs': logs, 'api': api, 'findings': findings, 'warnings': warnings,
                'next_steps': ['核对下方知识片段的适用范围和文档版本。',
                               '按相同请求编号核对日志与接口记录；业务状态未知时先查询，不重复执行写操作。',
                               '证据仍不足时，整理环境、服务、请求编号和脱敏摘要交由人工排查。'],
                'notice': '本地规则归纳，不调用问答模型，不自动判定根因。模拟接口无网络访问；粘贴日志和报告不写入数据库。常见敏感信息仅尽力隐藏，请先脱敏再粘贴。'}
