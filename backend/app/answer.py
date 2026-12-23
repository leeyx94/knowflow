"""基于已有证据生成可核对的排查回答；不调用生成式模型。"""


def build_answer(context, logs, knowledge, api):
    result = {'method': 'evidence_rules_v1', 'status': 'partial', 'confirmed': [],
              'unknowns': [], 'next_steps': [], 'questions': [],
              'notice': '回答由规则和知识原文摘录组成；接口为模拟数据，不代表真实业务状态。'}
    rid = context['request_id']
    if not rid:
        result['status'] = 'needs_clarification'
        result['questions'] = ['请提供唯一请求编号，并核对环境和服务后重新排查。']
        result['unknowns'] = ['尚未确定唯一请求，不能将多条请求的日志或接口状态合并作答。']
        return result
    rows = [r for r in logs['items'] if r['request_id'] == rid
            and r['environment'] == context['environment'] and r['service'] == context['service']]
    records = [a for a in api['items'] if isinstance(a.get('data'), dict)
               and all(a['data'].get(k) == context[k] for k in ('request_id', 'environment', 'service'))]
    codes = sorted({r['status_code'] for r in rows if r['status_code'] in (403, 429, 504)})
    conflict = False
    for code in codes:
        refs = [r['id'] for r in rows if r['status_code'] == code]
        result['confirmed'].append({'text': f'该请求的匹配日志记录了 HTTP {code}。', 'evidence_ids': refs})
        for record in records:
            data = record['data']
            if data.get('gateway_status') != code:
                conflict = True
                result['confirmed'].append({'text': '日志状态码与同请求的模拟接口记录不一致，需核对采集时间和记录版本。',
                                            'evidence_ids': [*refs, record['id']]})
        if code == 504:
            result['unknowns'].append('504 本身不能确认业务失败，也不能确认具体哪个上游导致超时。')
        elif code == 403:
            result['unknowns'].append('403 本身不能确定是角色、权限范围、有效期还是审批状态存在问题。')
        else:
            result['unknowns'].append('429 本身不能确定限流阈值或可重试时间；本轮未取得 Retry-After 响应头。')
        candidates = [k for k in knowledge['items'] if k['heading'] != '关联文档' and (
            str(code) in k['text'] or str(code) in k['heading'] or
            (code == 403 and '权限' in k['title'] and k['heading'] == '处理步骤') or
            (code in (429, 504) and ('429' in k['title'] or '504' in k['title']) and k['heading'] == '重试边界'))]
        for item in candidates:
            if not any(step['evidence_ids'] == [item['evidence_id']] for step in result['next_steps']):
                result['next_steps'].append({'text': '知识原文建议（请核对适用范围）：\n' + item['text'],
                                             'evidence_ids': [item['evidence_id']]})
        if not candidates:
            result['unknowns'].append(f'本轮未检索到可引用的 HTTP {code} 处理建议，请补充或核对知识资料。')
    for record in records:
        data = record['data']
        result['confirmed'].append({'text': f"同请求的模拟接口记录业务状态为 {data.get('state', 'unknown')}；这不是实际系统的状态确认。",
                                    'evidence_ids': [record['id']]})
        if 504 in codes and data.get('gateway_status') == 504 and data.get('state') == 'succeeded' and not conflict:
            refs = [r['id'] for r in rows if r['status_code'] == 504]
            result['confirmed'].append({'text': '这组模拟证据中，网关超时与业务成功同时存在，不能因 504 就重复发布。',
                                        'evidence_ids': [*refs, record['id']]})
    if not rows:
        result['questions'].append('请补充同环境、同服务、同请求编号的日志。')
    if not codes:
        result['unknowns'].append('尚未取得 504、403 或 429 的匹配日志，当前不能给出这三类故障的针对性回答。')
    if not records:
        result['questions'].append('请通过同环境、同服务的业务查询核对请求执行状态；接口缺失不等于业务未执行。')
    if len(codes) > 1:
        conflict = True
        result['unknowns'].append('同一请求出现多个目标状态码，需要核对时间、链路阶段和是否包含重试记录。')
    if conflict:
        result['status'] = 'conflict'
        result['questions'].append('请补充请求时间、链路阶段及最新状态，先解决证据冲突再决定操作。')
    elif codes and records and result['next_steps']:
        result['status'] = 'answered'
    return result
