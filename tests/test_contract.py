import asyncio
import json
from pathlib import Path
from fastmcp import Client
from decision_radar.core import Store, compare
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
