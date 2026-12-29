import argparse
import json
import os
from pathlib import Path
from .core import Store, RadarError, compare
from .evidence import fetch


def approve(operation, decision_id, version, patch):
    print(json.dumps({'operation':operation, 'decision_id':decision_id, 'expected_version':version, 'patch':patch}, indent=2))
    return input('Type APPROVE to apply exactly this change: ').strip() == 'APPROVE'


def main():
    parser = argparse.ArgumentParser(description='Local human-mediated Decision Radar host')
    parser.add_argument('command', choices=['seed', 'review'])
    parser.add_argument('--store', default=os.environ.get('RADAR_STORE', 'storage/decisions.json'))
    parser.add_argument('--example', default='examples/orbit.json')
    parser.add_argument('--decision', default='orbit-cloud')
    args = parser.parse_args()
    store = Store(args.store, writable=True)
    try:
        if args.command == 'seed':
            item = json.loads(Path(args.example).read_text(encoding='utf-8'))
            if approve('create', item['id'], None, item):
                print(json.dumps(store.create(item, 'approved'), indent=2))
        else:
            decision = store.get(args.decision)
            assumptions = decision['assumptions']
            for a in assumptions:
                result = fetch(a['source_url'], set(filter(None, os.environ.get('RADAR_ALLOWED_URLS', '').splitlines())))
                print(json.dumps(result, indent=2))
                if result['status'] != 'ok':
                    print('No change saved; resolve the source error and retry.')
                    return
                print('Comparison:', compare(a['baseline'], result))
                a['observation'] = result
                a['review_note'] = 'Review the observed source value against the recorded baseline; this does not establish a change to any contract.'
            patch = {'assumptions': assumptions}
            if approve('update', decision['id'], decision['version'], patch):
                print(json.dumps(store.update(decision['id'], decision['version'], patch, 'approved'), indent=2))
            else:
                print('No change saved.')
    except (RadarError, OSError, ValueError) as e:
        print(f'Could not complete request: {e}')

if __name__ == '__main__':
    main()

