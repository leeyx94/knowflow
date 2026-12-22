import json

import pytest
from fastapi.testclient import TestClient

from app.investigation import EXAMPLES
from app.main import create_app
from test_api import KNOWLEDGE, payload
from test_retrieval import FakeEmbedding, wait_index


@pytest.fixture
def fixture(tmp_path):
    app = create_app(tmp_path / 'investigation.db', KNOWLEDGE, FakeEmbedding())
    with TestClient(app) as client:
        yield client, app


def example(index=0):
    return {key: value for key, value in EXAMPLES[index].items() if key != 'name'}


def test_three_demo_cases_and_read_only_interfaces(fixture):
    client, _ = fixture
    examples = client.get('/api/investigations/examples').json()
    assert examples['mode'] == 'local_demo' and len(examples['items']) == 3
    for index, code in enumerate((504, 403, 429)):
        report = client.post('/api/investigations', json=example(index)).json()
        assert report['mode'] == 'local_demo'
        assert any(row['status_code'] == code for row in report['logs']['items'])
        assert report['api']['status'] == 'found'
        evidence = report['api']['items'][0]
        assert evidence['data']['gateway_status'] == code
        response = client.get(evidence['operation'].removeprefix('GET ')).json()
        assert response['item'] == evidence['data']
        assert report['knowledge']['items']
    request = client.get('/api/demo/requests/req-demo-timeout').json()['item']
    deployment = client.get('/api/demo/deployments/' + request['deployment_id']).json()['item']
    assert request['state'] == deployment['state'] == 'succeeded'
    assert client.post('/api/demo/requests/req-demo-timeout', json={}).status_code == 405


def test_combines_matching_log_and_api_evidence_without_calling_it_root_cause(fixture):
    client, _ = fixture
    report = client.post('/api/investigations', json=example()).json()
    finding = next(f for f in report['findings'] if '业务记录已成功' in f['title'])
    assert finding['evidence_ids'] == ['L2', 'A1']
    evidence_ids = ({r['id'] for r in report['logs']['items']} | {r['id'] for r in report['api']['items']}
                    | {r['evidence_id'] for r in report['knowledge']['items']})
    assert all(set(f['evidence_ids']) <= evidence_ids for f in report['findings'])
    assert '不自动判定根因' in report['notice']
    assert report['knowledge']['mode'] == 'keyword_fallback'
    assert any('504' in hit['text'] for hit in report['knowledge']['items'])


def test_uses_existing_hybrid_index_and_does_not_save_logs_or_search_runs(fixture):
    client, app = fixture
    client.post('/api/retrieval/index')
    assert wait_index(client)['state'] == 'ready'
    report = client.post('/api/investigations', json=example()).json()
    assert report['knowledge']['mode'] == 'hybrid'
    assert all(hit['evidence_id'].startswith('K') for hit in report['knowledge']['items'])
    with app.state.store.connect() as db:
        assert db.execute('SELECT count(*) FROM search_runs').fetchone()[0] == 0
        assert db.execute('SELECT count(*) FROM search_feedback').fetchone()[0] == 0


def test_fallback_uses_current_published_versions_only(fixture):
    client, _ = fixture
    doc = client.get('/api/documents/kb-009').json()
    client.put('/api/documents/kb-009', json={**{k: doc[k] for k in payload()},
                                           'expected_version': doc['version'], 'status': 'archived'})
    report = client.post('/api/investigations', json=example()).json()
    assert all(hit['document_id'] != 'kb-009' for hit in report['knowledge']['items'])


def test_environment_service_and_explicit_request_are_isolated(fixture):
    client, _ = fixture
    value = example()
    value['environment'] = 'production'
    report = client.post('/api/investigations', json=value).json()
    assert report['logs']['items'] == [] and report['logs']['excluded_lines'] == 2
    assert report['api']['status'] == 'not_found'
    assert not any('业务记录已成功' in f['title'] for f in report['findings'])
    assert client.get('/api/demo/requests/req-demo-timeout?environment=production').status_code == 404
    assert client.get('/api/demo/deployments/deploy-demo-001?service=other').status_code == 404
    value = example()
    value['logs'] += '\n' + example(1)['logs']
    report = client.post('/api/investigations', json=value).json()
    assert report['logs']['excluded_lines'] == 1
    assert all(row['request_id'] == value['request_id'] for row in report['logs']['items'])


def test_multiple_requests_require_clarification_and_single_request_is_inferred(fixture):
    client, _ = fixture
    value = {**example(), 'request_id': ''}
    report = client.post('/api/investigations', json=value).json()
    assert report['context']['request_id'] == 'req-demo-timeout'
    value['logs'] += '\n' + example(1)['logs']
    report = client.post('/api/investigations', json=value).json()
    assert report['context']['request_id'] == ''
    assert report['api']['status'] == 'needs_input'
    assert len(report['candidate_request_ids']) == 2
    assert not any(f['evidence_ids'] for f in report['findings'])
    assert any('多个请求编号' in warning for warning in report['warnings'])


def test_missing_context_malformed_lines_and_unknown_request_are_not_fabricated(fixture):
    client, _ = fixture
    value = {**example(), 'logs': 'not a structured log\n[]\nlevel=ERROR status_code=504 request_id=req-demo-timeout'}
    report = client.post('/api/investigations', json=value).json()
    assert report['logs']['unparsed_lines'] == 2
    assert report['logs']['unscoped_lines'] == 1
    assert not any('业务记录已成功' in f['title'] for f in report['findings'])
    value['request_id'] = 'unknown-request'
    value['logs'] = ''
    report = client.post('/api/investigations', json=value).json()
    assert report['api']['status'] == 'not_found'
    assert '不能据此认定请求未执行' in report['api']['notice']


def test_common_secrets_and_unknown_json_fields_are_not_returned(fixture):
    client, _ = fixture
    message = 'authorization=Bearer abc-secret token="two word secret" password=hunter-example user=user@example.com phone=13812345678'
    value = {**example(), 'logs': json.dumps({'environment': 'test', 'service': 'release-api',
        'request_id': 'req-demo-timeout', 'level': 'ERROR', 'status_code': 504,
        'message': message, 'headers': {'Authorization': 'nested-secret'}, 'private': 'private-value'})}
    response = client.post('/api/investigations', json=value)
    assert response.status_code == 200
    for secret in ('abc-secret', 'two word secret', 'hunter-example', 'user@example.com', '13812345678', 'nested-secret', 'private-value'):
        assert secret not in response.text
    assert '已隐藏' in response.text


def test_one_source_failure_does_not_discard_other_sources(fixture, monkeypatch):
    client, app = fixture
    def unavailable(*args, **kwargs):
        raise RuntimeError('source unavailable')
    monkeypatch.setattr(app.state.investigation.api, 'query', unavailable)
    report = client.post('/api/investigations', json=example()).json()
    assert report['api']['status'] == 'unavailable'
    assert report['knowledge']['items'] and report['logs']['items']
    monkeypatch.setattr(app.state.store, 'list', unavailable)
    report = client.post('/api/investigations', json=example()).json()
    assert report['knowledge']['status'] == 'unavailable'
    assert report['logs']['items']


@pytest.mark.parametrize('change', [
    {'question': ' '}, {'question': 'x'*301}, {'logs': 'x'*50001}, {'request_id': 'bad/id'},
    {'service': 'http://localhost'}, {'environment': 'unknown'}, {'url': 'http://localhost'},
])
def test_bounded_input_and_no_arbitrary_url_or_tool_selection(fixture, change):
    client, _ = fixture
    assert client.post('/api/investigations', json={**example(), **change}).status_code == 422
