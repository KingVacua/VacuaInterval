"""Workflow lint: lane guards, timeouts, pinned actions, capability registry coverage.

Report mode never fails on findings; it writes a one-line summary the CI job name
can show. Enforce mode (registry "mode": "enforce", or --strict) exits 1 on any
finding. The registry is set to enforce, so every new workflow must be
registered and clean. Bad input files and bad arguments fail with one Error line.
"""
import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path

SHA = re.compile(r'@[0-9a-f]{40}(\s|$)')
JOB = re.compile(r'^  ([A-Za-z0-9_-]+):\s*$')
MAX_BYTES = 1048576


class CliError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise CliError('invalid arguments')


def _one_line(text):
    return ' '.join(str(text).split())


def _same_path(first, second):
    try:
        return os.path.realpath(os.path.abspath(os.fspath(first))) == os.path.realpath(os.path.abspath(os.fspath(second)))
    except (TypeError, ValueError, OSError):
        return False


def scan(text):
    if not isinstance(text, str):
        raise ValueError('workflow text is invalid')
    lines = text.splitlines()
    result = {'reusable': bool(re.search(r'^\s*workflow_call:', text, re.M)),
              'concurrency': bool(re.search(r'^concurrency:', text, re.M)),
              'permissions': bool(re.search(r'^permissions:', text, re.M)),
              'target': bool(re.search(r'^\s*pull_request_target:', text, re.M)),
              'unpinned': [], 'jobs_without_timeout': []}
    for line in lines:
        m = re.match(r'^\s*-?\s*uses:\s*(\S+)', line)
        if m:
            ref = m.group(1)
            if not (ref.startswith('./') or ref.startswith('docker://')) and not SHA.search(ref + ' '):
                result['unpinned'].append(ref)
    in_jobs = False
    job = None
    body = {}
    for line in lines:
        if re.match(r'^jobs:\s*$', line):
            in_jobs = True
            continue
        if in_jobs and re.match(r'^\S', line):
            in_jobs = False
        if not in_jobs:
            continue
        m = JOB.match(line)
        if m:
            job = m.group(1)
            body[job] = []
            continue
        if job:
            body[job].append(line)
    for name, rows in body.items():
        calls = any(r.startswith('    uses:') for r in rows)
        if not calls and not any(r.startswith('    timeout-minutes:') for r in rows):
            result['jobs_without_timeout'].append(name)
    return result


def _no_duplicate_keys(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError('duplicate key')
        out[key] = value
    return out


def _bad_constant(value):
    raise ValueError('invalid JSON constant')


def _validate_registry(registry):
    if not isinstance(registry, dict):
        raise ValueError('registry is not an object')
    if any(key not in ('version', 'mode', 'note', 'workflows') for key in registry):
        raise ValueError('registry has an unknown field')
    if 'mode' in registry and registry['mode'] not in ('report', 'enforce'):
        raise ValueError('registry mode is invalid')
    workflows = registry.get('workflows')
    if not isinstance(workflows, dict):
        raise ValueError('registry workflows is not an object')
    for name, entry in workflows.items():
        if not isinstance(name, str) or not name or '/' in name or '\\' in name or '\x00' in name:
            raise ValueError('registry workflow name is invalid')
        if not isinstance(entry, dict):
            raise ValueError('registry workflow entry is not an object')
    return registry


def _workflow_files(root):
    wf_dir = Path(root) / '.github' / 'workflows'
    if not wf_dir.is_dir():
        raise ValueError('workflow directory missing')
    return sorted(list(wf_dir.glob('*.yml')) + list(wf_dir.glob('*.yaml')), key=lambda p: p.name)


def _read_bytes(path, what):
    try:
        p = Path(path)
        if not p.is_file():
            raise CliError(what + ' file missing')
        if p.stat().st_size > MAX_BYTES:
            raise CliError(what + ' file too large')
        raw = p.read_bytes()
    except CliError:
        raise
    except (OSError, TypeError, ValueError):
        raise CliError(what + ' file unreadable')
    if len(raw) > MAX_BYTES:
        raise CliError(what + ' file too large')
    return raw


def _read_text(path, what):
    raw = _read_bytes(path, what)
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        raise CliError(what + ' file is not valid UTF-8')


def _workflow_text(path):
    text = _read_text(path, 'workflow')
    if any(ord(ch) < 32 and ch not in '\n\r\t' for ch in text):
        raise CliError('workflow file is corrupt')
    if not text.strip():
        raise CliError('workflow file is empty')
    lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith('#')]
    if lines and lines[0] in ('---', '...'):
        lines = lines[1:]
    if not lines or lines[0].startswith(('-', '[', '{')) or ':' not in lines[0]:
        raise CliError('workflow file is not a mapping')
    return text


def _load_registry(path):
    text = _read_text(path, 'registry')
    if not text.strip():
        raise CliError('registry JSON is empty')
    try:
        data = json.loads(text, object_pairs_hook=_no_duplicate_keys, parse_constant=_bad_constant)
    except (ValueError, TypeError, RecursionError):
        raise CliError('registry JSON is invalid')
    try:
        return _validate_registry(data)
    except ValueError:
        raise CliError('registry structure is invalid')


def lint(root, registry):
    registry = _validate_registry(registry)
    root_path = Path(root)
    if not root_path.is_dir():
        raise ValueError('root directory missing')
    files = _workflow_files(root)
    if not files:
        raise ValueError('no workflow files found')
    known = registry.get('workflows', {})
    counts = {'UNREGISTERED': 0, 'NO_CONCURRENCY': 0, 'NO_TIMEOUT': 0, 'UNPINNED': 0,
              'NO_PERMISSIONS': 0, 'TARGET_TRIGGER': 0, 'STALE_REGISTRY': 0}
    findings = []

    def add(name, key, detail=''):
        counts[key] += 1
        findings.append({'workflow': name, 'code': key, 'detail': detail})

    for p in files:
        r = scan(_workflow_text(p))
        if p.name not in known:
            add(p.name, 'UNREGISTERED')
        if not r['reusable'] and not r['concurrency']:
            add(p.name, 'NO_CONCURRENCY')
        if r['jobs_without_timeout']:
            add(p.name, 'NO_TIMEOUT', ','.join(r['jobs_without_timeout']))
        if r['unpinned']:
            add(p.name, 'UNPINNED', ','.join(r['unpinned'])[:200])
        if not r['permissions']:
            add(p.name, 'NO_PERMISSIONS')
        if r['target']:
            add(p.name, 'TARGET_TRIGGER')
    names = {p.name for p in files}
    for n in sorted(known):
        if n not in names:
            add(n, 'STALE_REGISTRY')
    return counts, findings, len(files)


def summary(counts, total):
    bad = ';'.join(k + ':' + str(v) for k, v in counts.items() if v)
    return ('OK' if not bad else bad) + ';WORKFLOWS:' + str(total)


def markdown(line, findings):
    rows = ['## Ecosystem lint', '', 'Result: `' + line + '`', '']
    if findings:
        rows += ['| Code | Workflow | Detail |', '|---|---|---|']
        for f in findings[:100]:
            cell = lambda v: str(v).replace('|', '/').replace('\n', ' ')[:120]
            rows.append('| ' + cell(f['code']) + ' | ' + cell(f['workflow']) + ' | ' + cell(f['detail']) + ' |')
        if len(findings) > 100:
            rows += ['', 'Showing 100 of ' + str(len(findings)) + ' findings; the artifact has all of them.']
    else:
        rows.append('No findings.')
    rows += ['', 'A finding fails the run when the registry mode is enforce, or with --strict. Report mode only lists it.']
    return '\n'.join(rows) + '\n'


def _atomic_write(path, text, append=False):
    if isinstance(path, os.PathLike):
        path = os.fspath(path)
    if not isinstance(path, str) or not path or '\x00' in path:
        raise CliError('invalid output path')
    if os.path.islink(path):
        raise CliError('output path is a symlink')
    file_path = os.path.abspath(path)
    directory = os.path.dirname(file_path) or '.'
    if not os.path.isdir(directory):
        raise CliError('output directory missing')
    old = ''
    if append and os.path.exists(path):
        if not os.path.isfile(path) or os.path.islink(path):
            raise CliError('output path is not a file')
        try:
            with open(path, encoding='utf-8') as fh:
                old = fh.read()
        except (OSError, UnicodeDecodeError):
            raise CliError('output file unreadable')
    fd = tmp = None
    try:
        fd, tmp = tempfile.mkstemp(dir=directory, prefix='.tmp-')
        with os.fdopen(fd, 'w', encoding='utf-8') as fh:
            fd = None
            fh.write(old + text)
        if os.path.islink(path):
            raise CliError('output path is a symlink')
        os.replace(tmp, path)
        tmp = None
    except CliError:
        raise
    except OSError:
        raise CliError('cannot write output')
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def main(argv=None):
    ap = _Parser()
    ap.add_argument('--root', default='.')
    ap.add_argument('--registry', default='ecosystem/registry.json')
    ap.add_argument('--github-output')
    ap.add_argument('--step-summary')
    ap.add_argument('--report')
    ap.add_argument('--strict', action='store_true')
    try:
        a = ap.parse_args(argv)
        registry = _load_registry(a.registry)
        counts, findings, total = lint(a.root, registry)
        line = summary(counts, total)
        report_text = json.dumps({'summary': line, 'counts': counts, 'findings': findings},
                                 indent=2, sort_keys=True) + '\n'
        inputs = [a.registry]
        try:
            inputs += [str(p) for p in _workflow_files(a.root)]
        except (OSError, ValueError):
            pass
        for out in (a.report, a.step_summary, a.github_output):
            if out and any(_same_path(out, inp) for inp in inputs):
                raise CliError('output path conflicts with input')
        if a.report:
            _atomic_write(a.report, report_text)
        if a.step_summary:
            _atomic_write(a.step_summary, markdown(line, findings), append=True)
        if a.github_output:
            _atomic_write(a.github_output, 'summary=' + re.sub(r'[^A-Za-z0-9:;_.-]', '', line) + '\n', append=True)
    except (CliError, ValueError) as exc:
        print('Error: ' + _one_line(str(exc)), file=sys.stderr)
        return 2
    except Exception:
        print('Error: unexpected failure', file=sys.stderr)
        return 1
    print(line)
    for f in findings[:200]:
        print(f['code'], f['workflow'], f['detail'])
    enforce = a.strict or registry.get('mode') == 'enforce'
    return 1 if enforce and findings else 0


if __name__ == '__main__':
    sys.exit(main())
