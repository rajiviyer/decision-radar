import os
from pathlib import Path
from fastmcp import FastMCP
from mcp.types import ToolAnnotations
from prefab_ui.components import Heading, Text, Column
from .core import Store, RadarError, compare
from .evidence import fetch


def make_server(store):
    mcp = FastMCP('Decision Radar')
    read = ToolAnnotations(readOnlyHint=True, destructiveHint=False)
    write = ToolAnnotations(readOnlyHint=False, destructiveHint=False)

    def call(fn, *args):
        try:
            return {'ok': True, 'result': fn(*args)}
        except RadarError as e:
            return {'ok': False, 'error': str(e)}

    @mcp.tool(annotations=read)
    def get_decision(decision_id: str) -> dict:
        """Read a saved decision and audit history."""
        return call(store.get, decision_id)

    @mcp.tool(annotations=write)
    def create_decision(decision: dict, approval: str = '') -> dict:
        """Create a decision after the host obtains explicit approval."""
        return call(store.create, decision, approval)

    @mcp.tool(annotations=write)
    def update_decision(decision_id: str, expected_version: int, patch: dict, approval: str = '') -> dict:
        """Update a decision after the host previews this exact patch and obtains explicit approval."""
        return call(store.update, decision_id, expected_version, patch, approval)

    @mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True))
    def delete_decision(decision_id: str, expected_version: int, approval: str = '') -> dict:
        """Delete a decision after explicit host approval; retain a tombstone."""
        return call(store.delete, decision_id, expected_version, approval)

    @mcp.tool(annotations=read)
    def fetch_evidence(decision_id: str, assumption_id: str) -> dict:
        """Retrieve untrusted JSON evidence from the explicitly configured HTTPS source without saving it."""
        try:
            decision = store.get(decision_id)
            assumption = next((a for a in decision['assumptions'] if a['id'] == assumption_id), None)
            if not assumption:
                raise RadarError('NOT_FOUND: Assumption does not exist. Check its ID.')
            allowed = set(filter(None, os.environ.get('RADAR_ALLOWED_URLS', '').splitlines()))
            observation = fetch(assumption['source_url'], allowed)
            return {'ok': observation['status'] == 'ok', 'observation': observation, 'comparison': compare(assumption['baseline'], observation)}
        except RadarError as e:
            return {'ok': False, 'error': str(e)}

    @mcp.tool(app=True, annotations=read)
    def show_decision_radar(decision_id: str):
        """Render a Prefab dashboard for a saved decision."""
        try:
            decision = store.get(decision_id)
            with Column() as view:
                Heading(decision['title'])
                Text(f"Owner: {decision['owner']} · Status: {decision['status']} · Version: {decision['version']}")
                Text(f"Review date: {decision['review_date'] or 'Not set'}")
                for a in decision['assumptions']:
                    Heading(a['statement'], level=2)
                    Text(f"Comparison: {compare(a['baseline'], a['observation'])}")
                    Text(f"Baseline: {a['baseline']}")
                    Text(f"Last saved observation: {a['observation'] or 'None'}")
                    Text(f"Source: {a['source_url']}")
                    Text(f"Review note: {a['review_note'] or 'None'}")
                Heading('Audit trail', level=2)
                for event in decision['audit']:
                    Text(f"{event['timestamp']} · {event['actor']} · {event['action']} · {', '.join(event['changed_fields'])}")
            return view
        except RadarError as e:
            return Text(str(e))
    return mcp


def main():
    path = Path(os.environ.get('RADAR_STORE', 'storage/decisions.json'))
    make_server(Store(path, writable=os.environ.get('RADAR_WRITABLE') == '1')).run()

if __name__ == '__main__':
    main()
