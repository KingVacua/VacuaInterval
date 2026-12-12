"""Put back a review-watch guard file that is missing from the working tree.

restore-manifest.json records the blob of each guard file. A check lists every
recorded file as intact, missing or modified. --restore writes back only a
missing file, from the recorded blob in the Git object store. It never
overwrites a file a person changed, never touches a narrative source, the
review document or the report, and never commits.

The manifest can name a file in this folder only. This script is the local
repair path; it does not approve anything and it does not change history.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / 'restore-manifest.json'
REPO = HERE.parents[3]
FIELDS = {'schema_version', 'files'}


class Blocked(ValueError):
    """A state this script must not repair."""


def git(*args):
    try:
        return subprocess.check_output(['git', '-C', str(REPO), *args],
                                       stderr=subprocess.DEVNULL, timeout=20)
    except (subprocess.SubprocessError, OSError):
        raise Blocked('GIT_READ_FAILED') from None


def is_blob(value):
    return type(value) is str and re.fullmatch('[0-9a-f]{40}', value) is not None


def repo_root():
    top = Path(git('rev-parse', '--show-toplevel').decode().strip()).resolve()
    if top != REPO:
        raise Blocked('UNEXPECTED_REPO_ROOT')


def manifest():
    try:
        data = json.loads(MANIFEST.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise Blocked('MANIFEST_UNREADABLE') from None
    if type(data) is not dict or set(data) != FIELDS:
        raise Blocked('MANIFEST_FIELDS')
    if data['schema_version'] != 1:
        raise Blocked('MANIFEST_VERSION')
    files = data['files']
    if type(files) is not dict or not files or len(files) > 50:
        raise Blocked('MANIFEST_FILES')
    for name, blob in files.items():
        if type(name) is not str or not name or '/' in name or name in ('.', '..'):
            raise Blocked('MANIFEST_PATH')
        if not is_blob(blob):
            raise Blocked('MANIFEST_BLOB')
    return files


def state(files):
    out = {}
    for name, blob in files.items():
        path = HERE / name
        if path.is_symlink():
            out[name] = 'unsafe'
        elif not path.is_file():
            out[name] = 'missing'
        else:
            got = git('hash-object', str(path)).decode().strip()
            out[name] = 'intact' if got == blob else 'modified'
    return out


def restore(files, states):
    """Write back a missing file only. Return the names that were restored."""
    done = []
    for name, blob in sorted(files.items()):
        if states[name] != 'missing':
            continue
        (HERE / name).write_bytes(git('cat-file', 'blob', blob))
        done.append(name)
    return done


def report(states):
    for name in sorted(states):
        print(name + ': ' + states[name])


def main(argv=None):
    parser = argparse.ArgumentParser(description='Check or restore the review-watch guard files.')
    parser.add_argument('--check', action='store_true', help='check only (default)')
    parser.add_argument('--restore', action='store_true', help='write back missing files')
    args = parser.parse_args(argv)
    try:
        repo_root()
        files = manifest()
        states = state(files)
    except (Blocked, ValueError, KeyError, TypeError, OSError) as exc:
        code = str(exc) if isinstance(exc, Blocked) else type(exc).__name__
        print('restore could not run: ' + code)
        return 1
    report(states)
    if not args.restore:
        return 0 if set(states.values()) == {'intact'} else 1
    try:
        done = restore(files, states)
        states = state(files)
    except (Blocked, OSError) as exc:
        code = str(exc) if isinstance(exc, Blocked) else type(exc).__name__
        print('restore could not finish: ' + code)
        return 1
    if done:
        print('restored: ' + ', '.join(done))
    report(states)
    left = sorted(n for n, s in states.items() if s != 'intact')
    if left:
        print('a person must look at: ' + ', '.join(left))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
