"""Opt-in end-to-end stdio tests against the locally built Docker image."""

import asyncio
import copy
import json
import os
from pathlib import Path
import subprocess
import time
import uuid

import pytest
from fastmcp import Client
from fastmcp.client.transports import StdioTransport


pytestmark = pytest.mark.skipif(
    os.environ.get('RADAR_DOCKER_TESTS') != '1',
    reason='Set RADAR_DOCKER_TESTS=1 after building the decision-radar image',
)


def test_container_stdio_persistence_permissions_and_source_safety():
    image = os.environ.get('RADAR_DOCKER_IMAGE', 'decision-radar:local')
    volume = 'decision-radar-test-' + uuid.uuid4().hex
    subprocess.run(['docker', 'volume', 'create', volume], check=True, capture_output=True, timeout=30)

    def client(writable=False, allowlist=''):
        args = [
            'run', '--rm', '-i', '--label', f'decision-radar-test-id={volume}',
            '--mount', f'type=volume,source={volume},target=/data',
        ]
        if writable:
            args.extend(['-e', 'RADAR_WRITABLE=1'])
        if allowlist:
            args.extend(['-e', f'RADAR_ALLOWED_URLS={allowlist}'])
        args.append(image)
        return Client(StdioTransport(command='docker', args=args), init_timeout=60)

    async def check():
        example = json.loads(Path('examples/orbit.json').read_text(encoding='utf-8'))
        example['assumptions'][0]['source_url'] = 'https://127.0.0.1/price.json'
        async with client(writable=True) as writable:
            tools = {tool.name for tool in await writable.list_tools()}
            assert {'create_decision', 'get_decision', 'update_decision', 'delete_decision', 'fetch_evidence', 'show_decision_radar'} <= tools
            created = (await writable.call_tool('create_decision', {'decision': example, 'approval': 'approved'})).data
            assert created['ok'] and created['result']['version'] == 1
            updated = (await writable.call_tool('update_decision', {'decision_id': 'orbit-cloud', 'expected_version': 1, 'patch': {'owner': 'Container test'}, 'approval': 'approved'})).data
            assert updated['ok'] and updated['result']['version'] == 2

        async with client(allowlist='https://127.0.0.1/price.json') as readonly:
            saved = (await readonly.call_tool('get_decision', {'decision_id': 'orbit-cloud'})).data
            assert saved['ok'] and saved['result']['owner'] == 'Container test'
            before = copy.deepcopy(saved['result'])
            for name, args in [
                ('create_decision', {'decision': example, 'approval': 'approved'}),
                ('update_decision', {'decision_id': 'orbit-cloud', 'expected_version': 2, 'patch': {'owner': 'Forbidden'}, 'approval': 'approved'}),
                ('delete_decision', {'decision_id': 'orbit-cloud', 'expected_version': 2, 'approval': 'approved'}),
            ]:
                denied = (await readonly.call_tool(name, args)).data
                assert not denied['ok'] and 'PERMISSION_DENIED' in denied['error']
            evidence = (await readonly.call_tool('fetch_evidence', {'decision_id': 'orbit-cloud', 'assumption_id': 'standard-price'})).data
            assert not evidence['ok'] and evidence['comparison'] == 'source_unavailable'
            assert 'non-public address' in evidence['observation']['error']
            saved = (await readonly.call_tool('get_decision', {'decision_id': 'orbit-cloud'})).data
            assert saved['result'] == before
            view = await readonly.call_tool('show_decision_radar', {'decision_id': 'orbit-cloud'})
            assert view.structured_content

        async with client(writable=True) as writable:
            deleted = (await writable.call_tool('delete_decision', {'decision_id': 'orbit-cloud', 'expected_version': 2, 'approval': 'approved'})).data
            assert deleted['ok'] and deleted['result']['deleted']
        async with client() as readonly:
            missing = (await readonly.call_tool('get_decision', {'decision_id': 'orbit-cloud'})).data
            assert not missing['ok'] and 'NOT_FOUND' in missing['error']

    try:
        asyncio.run(check())
    finally:
        # Closing a stdio client may terminate the Docker CLI before its server
        # container exits. Remove only containers labeled with this test's UUID.
        deadline = time.monotonic() + 20
        while True:
            containers = subprocess.run(
                ['docker', 'ps', '-aq', '--filter', f'label=decision-radar-test-id={volume}'],
                check=True, capture_output=True, text=True, timeout=30,
            ).stdout.split()
            if containers:
                # --rm can remove a container between listing and this call.
                subprocess.run(['docker', 'rm', '-f', *containers], capture_output=True, timeout=30)
            removed = subprocess.run(['docker', 'volume', 'rm', volume], capture_output=True, text=True, timeout=30)
            if removed.returncode == 0:
                break
            if time.monotonic() >= deadline:
                raise RuntimeError(f'Could not remove the test volume: {removed.stderr.strip()}')
            time.sleep(0.25)
