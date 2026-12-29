import asyncio
import copy
import json
from pathlib import Path
import pytest
from fastmcp import Client
from decision_radar.core import Store, compare
from decision_radar.evidence import fetch
from decision_radar.server import make_server

EXAMPLE = json.loads(Path('examples/orbit.json').read_text())


def run(coro):
    return asyncio.run(coro)


def value(result):
    return result.data


def test_mcp_contract_and_lifecycle(tmp_path):
    async def check():
        server = make_server(Store(tmp_path / 'store.json', writable=True))
        async with Client(server) as client:
            tools = {t.name:t for t in await client.list_tools()}
            assert set(tools) >= {'get_decision','create_decision','update_decision','delete_decision','fetch_evidence','show_decision_radar'}
            assert tools['get_decision'].annotations.readOnlyHint
            assert not tools['update_decision'].annotations.readOnlyHint
            assert 'expected_version' in tools['update_decision'].inputSchema['properties']
            result = value(await client.call_tool('create_decision', {'decision':EXAMPLE, 'approval':'approved'}))
            assert result['ok'] and result['result']['version'] == 1
            result = value(await client.call_tool('update_decision', {'decision_id':'orbit-cloud','expected_version':1,'patch':{'owner':'New owner'},'approval':'approved'}))
            assert result['ok'] and result['result']['version'] == 2
            result = value(await client.call_tool('get_decision', {'decision_id':'orbit-cloud'}))
            assert result['result']['owner'] == 'New owner' and len(result['result']['audit']) == 2
            result = value(await client.call_tool('delete_decision', {'decision_id':'orbit-cloud','expected_version':2,'approval':'approved'}))
            assert result['result']['deleted']
            result = value(await client.call_tool('get_decision', {'decision_id':'orbit-cloud'}))
            assert not result['ok'] and 'NOT_FOUND' in result['error']
            assert json.loads((tmp_path / 'store.json').read_text())['tombstones'][0]['decision_id'] == 'orbit-cloud'
    run(check())


def test_read_only_denies_all_writes(tmp_path):
    path = tmp_path / 'store.json'
    Store(path, True).create(EXAMPLE, 'approved')
    before = path.read_bytes()
    async def check():
        async with Client(make_server(Store(path))) as client:
            for name, args in [
                ('create_decision', {'decision': EXAMPLE, 'approval':'approved'}),
                ('update_decision', {'decision_id':'orbit-cloud','expected_version':1,'patch':{'owner':'x'},'approval':'approved'}),
                ('delete_decision', {'decision_id':'orbit-cloud','expected_version':1,'approval':'approved'}),
            ]:
                result = value(await client.call_tool(name, args))
                assert not result['ok'] and 'PERMISSION_DENIED' in result['error']
    run(check())
    assert before == path.read_bytes()


def test_conflict_and_failed_fetch_preserve_record(tmp_path):
    path = tmp_path / 'store.json'
    Store(path, True).create(EXAMPLE, 'approved')
    before = path.read_bytes()
    async def check():
        async with Client(make_server(Store(path, True))) as client:
            result = value(await client.call_tool('update_decision', {'decision_id':'orbit-cloud','expected_version':99,'patch':{'owner':'x'},'approval':'approved'}))
            assert not result['ok'] and 'VERSION_CONFLICT' in result['error']
            result = value(await client.call_tool('update_decision', {'decision_id':'orbit-cloud','expected_version':1,'patch':{'owner':'x'}}))
            assert not result['ok'] and 'APPROVAL_REQUIRED' in result['error']
            result = value(await client.call_tool('fetch_evidence', {'decision_id':'orbit-cloud','assumption_id':'standard-price'}))
            assert not result['ok'] and result['comparison'] == 'source_unavailable'
            assert 'retry' in result['observation']['error']
    run(check())
    assert before == path.read_bytes()


def test_comparison():
    baseline = EXAMPLE['assumptions'][0]['baseline']
    assert compare(baseline, None) == 'unreviewed'
    assert compare(baseline, {'status':'ok','value':baseline}) == 'no_change_detected'
    assert compare(baseline, {'status':'ok','value':dict(baseline, amount=32)}) == 'needs_review'
    assert compare(baseline, {'status':'ok','value':dict(baseline, currency='EUR')}) == 'needs_review'


def test_prefab_tool_returns_view(tmp_path):
    Store(tmp_path / 'store.json', True).create(EXAMPLE, 'approved')
    async def check():
        async with Client(make_server(Store(tmp_path / 'store.json'))) as client:
            result = await client.call_tool('show_decision_radar', {'decision_id':'orbit-cloud'})
            assert result.structured_content
    run(check())


def valid_observation():
    return {
        'source_url': EXAMPLE['assumptions'][0]['source_url'],
        'fetched_at': '2026-12-29T12:00:00+00:00',
        'status': 'ok',
        'http_status': 200,
        'value': {'amount': 32, 'currency': 'USD', 'unit': 'user', 'period': 'month'},
        'excerpt': 'Synthetic price: 32 USD per user per month',
        'extraction_method': 'JSON price object',
    }


@pytest.mark.parametrize('change', ['duplicate', 'baseline', 'baseline_date', 'source', 'remove', 'rename'])
def test_assumptions_cannot_lose_identity_or_baseline(tmp_path, change):
    path = tmp_path / 'store.json'
    store = Store(path, True)
    record = store.create(EXAMPLE, 'approved')
    assumptions = copy.deepcopy(record['assumptions'])
    if change == 'duplicate':
        assumptions.append(copy.deepcopy(assumptions[0]))
    elif change == 'baseline':
        assumptions[0]['baseline']['amount'] = 99
    elif change == 'baseline_date':
        assumptions[0]['baseline_date'] = '2027-01-01'
    elif change == 'source':
        assumptions[0]['source_url'] = 'https://example.com/other'
    elif change == 'remove':
        assumptions = [dict(assumptions[0], id='replacement')]
    elif change == 'rename':
        assumptions[0]['id'] = 'renamed'
    before = path.read_bytes()

    async def check():
        async with Client(make_server(store)) as client:
            result = value(await client.call_tool('update_decision', {
                'decision_id': 'orbit-cloud', 'expected_version': 1,
                'patch': {'assumptions': assumptions}, 'approval': 'approved',
            }))
            assert not result['ok'] and 'INVALID_INPUT' in result['error']
    run(check())
    assert path.read_bytes() == before


@pytest.mark.parametrize('change', ['partial', 'missing_time', 'bad_time', 'missing_source', 'wrong_source', 'failure'])
def test_invalid_observations_are_rejected(tmp_path, change):
    path = tmp_path / 'store.json'
    store = Store(path, True)
    record = store.create(EXAMPLE, 'approved')
    assumptions = copy.deepcopy(record['assumptions'])
    observation = valid_observation()
    if change == 'partial':
        observation['value'] = {'amount': 1}
    elif change == 'missing_time':
        del observation['fetched_at']
    elif change == 'bad_time':
        observation['fetched_at'] = '2026-12-29T12:00:00'
    elif change == 'missing_source':
        del observation['source_url']
    elif change == 'wrong_source':
        observation['source_url'] = 'https://example.com/other'
    else:
        observation.update(status='error', value=None)
    assumptions[0]['observation'] = observation
    before = path.read_bytes()

    async def check():
        async with Client(make_server(store)) as client:
            result = value(await client.call_tool('update_decision', {
                'decision_id': 'orbit-cloud', 'expected_version': 1,
                'patch': {'assumptions': assumptions}, 'approval': 'approved',
            }))
            assert not result['ok'] and 'INVALID_INPUT' in result['error']
    run(check())
    assert path.read_bytes() == before


def test_valid_observation_and_new_assumption_can_be_saved(tmp_path):
    store = Store(tmp_path / 'store.json', True)
    record = store.create(EXAMPLE, 'approved')
    assumptions = copy.deepcopy(record['assumptions'])
    assumptions[0]['observation'] = valid_observation()
    assumptions[0]['review_note'] = 'Review the price difference.'
    assumptions.append(dict(copy.deepcopy(assumptions[0]), id='another-price', observation=None))
    async def check():
        async with Client(make_server(store)) as client:
            result = value(await client.call_tool('update_decision', {
                'decision_id': 'orbit-cloud', 'expected_version': 1,
                'patch': {'assumptions': assumptions}, 'approval': 'approved',
            }))
            assert result['ok'] and result['result']['version'] == 2
            result = value(await client.call_tool('get_decision', {'decision_id': 'orbit-cloud'}))
            assert result['result']['assumptions'][0]['observation']['value']['amount'] == 32
            assert result['result']['assumptions'][0]['baseline']['amount'] == 25
            assert len(result['result']['assumptions']) == 2
    run(check())


def test_fetched_observation_can_be_saved(tmp_path, monkeypatch):
    class Response:
        status = 200

        def getheader(self, name, default=''):
            return 'application/json'

        def read(self, limit):
            return json.dumps({'price': valid_observation()['value']}).encode()

    class Connection:
        def __init__(self, host, port, address):
            pass

        def request(self, *args, **kwargs):
            pass

        def getresponse(self):
            return Response()

        def close(self):
            pass

    monkeypatch.setattr('decision_radar.evidence.socket.getaddrinfo', lambda *a, **k: [(None, None, None, None, ('93.184.216.34', 443))])
    monkeypatch.setattr('decision_radar.evidence.PinnedHTTPS', Connection)
    source = EXAMPLE['assumptions'][0]['source_url']
    observation = fetch(source, {source})
    assert observation['status'] == 'ok'
    store = Store(tmp_path / 'store.json', True)
    record = store.create(EXAMPLE, 'approved')
    record['assumptions'][0]['observation'] = observation
    updated = store.update('orbit-cloud', 1, {'assumptions': record['assumptions']}, 'approved')
    assert updated['assumptions'][0]['observation']['value']['amount'] == 32


def test_duplicate_assumptions_are_rejected_on_create(tmp_path):
    decision = copy.deepcopy(EXAMPLE)
    decision['assumptions'].append(copy.deepcopy(decision['assumptions'][0]))
    path = tmp_path / 'store.json'
    async def check():
        async with Client(make_server(Store(path, True))) as client:
            result = value(await client.call_tool('create_decision', {'decision': decision, 'approval': 'approved'}))
            assert not result['ok'] and 'INVALID_INPUT' in result['error']
    run(check())
    assert not path.exists()


def test_malformed_audit_returns_sanitized_dashboard_error(tmp_path):
    path = tmp_path / 'store.json'
    store = Store(path, True)
    store.create(EXAMPLE, 'approved')
    data = json.loads(path.read_text(encoding='utf-8'))
    data['decisions']['orbit-cloud']['audit'] = [{'action': 'create'}]
    path.write_text(json.dumps(data), encoding='utf-8')
    before = path.read_bytes()
    async def check():
        async with Client(make_server(store)) as client:
            result = value(await client.call_tool('get_decision', {'decision_id': 'orbit-cloud'}))
            assert not result['ok'] and 'STORE_CORRUPT' in result['error']
            dashboard = await client.call_tool('show_decision_radar', {'decision_id': 'orbit-cloud'})
            assert 'STORE_CORRUPT' in json.dumps(dashboard.structured_content)
    run(check())
    assert path.read_bytes() == before
