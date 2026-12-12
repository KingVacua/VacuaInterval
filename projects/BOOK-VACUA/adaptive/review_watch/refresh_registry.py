"""Check or refresh the review-watch registry baseline: source_commit and source blob lines.

Default action is a check. It fails when an in-scope source changed, was
removed, or was added at the checked commit and registry.json was not
refreshed, and it prints the exact lines to update. --write updates the
changed lines in place; it refuses while a source is new or removed, because
that needs a reviewer.

This script records revision agreement. It is not a review and it grants no
approval.
"""
import argparse
import json
import sys
from pathlib import Path

import review_watch as w

HERE = Path(__file__).resolve()
REGISTRY = HERE.with_name('registry.json')
REPO = HERE.parents[4]


def repo_root():
    """Stop when this folder is not four levels under the real Git root."""
    top = Path(w.git(REPO, 'rev-parse', '--show-toplevel').decode().strip()).resolve()
    if top != REPO:
        raise w.Blocked('UNEXPECTED_REPO_ROOT')


def head_of(ref):
    return w.git(REPO, 'rev-parse', ref).decode().strip()


def in_scope_blobs(config, ref):
    rows = w.tree(REPO, ref)
    return {p: r['blob'] for p, r in rows.items()
            if r['regular'] and w.in_scope(p, config['review_path'])}


def diff(config, blobs):
    sources = config['sources']
    changed = {p: blobs[p] for p in sources if p in blobs and blobs[p] != sources[p]}
    removed = sorted(p for p in sources if p not in blobs)
    new = {p: blobs[p] for p in sorted(blobs) if p not in sources}
    return changed, removed, new


def hint(config, head, changed, removed, new):
    """Name the exact lines to update. `new` may be a mapping or a plain list."""
    new_items = new.items() if isinstance(new, dict) else ((p, '') for p in new)
    lines = ['registry.json is stale: an in-scope source changed at ' + head + '.', '',
             'Edit projects/BOOK-VACUA/adaptive/review_watch/registry.json and update:',
             '  "source_commit": "' + head + '"']
    lines += ['  "' + p + '": "' + b + '"' for p, b in sorted(changed.items())]
    lines += ['  (removed) "' + p + '" needs a review decision' for p in removed]
    lines += ['  (new) "' + p + '"' + (': "' + b + '"' if b else '') + ' needs a coverage decision'
              for p, b in sorted(new_items)]
    lines += ['', 'Then commit registry.json with the source change. Do not re-baseline silently.',
              'Refresh only records revision agreement, not review or approval.',
              'Print the revision map: python3 projects/BOOK-VACUA/adaptive/review_watch/review_watch.py --plan',
              'Refresh the changed lines: python3 projects/BOOK-VACUA/adaptive/review_watch/refresh_registry.py --write']
    return '\n'.join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description='Check or refresh the review-watch baseline.')
    parser.add_argument('--check', action='store_true', help='check only (default)')
    parser.add_argument('--write', action='store_true', help='update registry.json')
    parser.add_argument('--ref', default='HEAD', help='commit to check against (default HEAD)')
    args = parser.parse_args(argv)
    try:
        config = w.registry(REGISTRY)
        repo_root()
        head = head_of(args.ref)
        changed, removed, new = diff(config, in_scope_blobs(config, head))
    except (w.Blocked, ValueError, KeyError, TypeError, OSError) as exc:
        code = str(exc) if isinstance(exc, w.Blocked) else type(exc).__name__
        print('refresh check could not run: ' + code)
        return 1
    if not changed and not removed and not new:
        print('registry baseline is current at ' + head + ': source_commit ' + config['source_commit'])
        return 0
    print(hint(config, head, changed, removed, new))
    if not args.write:
        return 1
    if removed:
        print('refusing to write: a registered source is gone; a reviewer must decide first.')
        return 1
    if new:
        print('refusing to write: a new in-scope source needs a coverage decision; add its line first.')
        return 1
    config['sources'].update(changed)
    config['source_commit'] = head
    w.validate(config)
    REGISTRY.write_text(json.dumps(config, indent=2, sort_keys=True) + '\n')
    print('wrote registry.json: source_commit ' + head + ', ' + str(len(changed)) + ' source line(s) updated')
    return 0


if __name__ == '__main__':
    sys.exit(main())
