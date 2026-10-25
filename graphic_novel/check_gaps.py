"""Report missing capability contracts; never edit or approve code automatically."""
import argparse
import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'graphic_novel'
REQUIRED = {'INTAKE_AUTH','DB_INTEGRATION','WORKER_LIFECYCLE','ENGINE_ADAPTERS','APPROVAL_COMMIT','PRODUCTION_OPERATIONS'}

def inspect(root=ROOT):
    base = root / 'graphic_novel'
    manifest = json.loads((base / 'gaps.json').read_text())
    findings = []
    entries = manifest.get('capabilities', [])
    ids = [item['id'] for item in entries]
    if set(ids) != REQUIRED or len(ids) != len(set(ids)):
        findings.append({'id':'MANIFEST_DRIFT','severity':'error','fix':'Restore the required unique capability IDs; review scope changes explicitly.'})
    for item in entries:
        target = (root / item['target']).resolve()
        if root.resolve() not in target.parents or not target.is_file():
            findings.append({'id':item['id'],'severity':'error','fix':'Restore the declared in-project target file.'})
            continue
        if item['status'] != 'implemented':
            findings.append({'id':item['id'],'severity':'warning','fix':item['fix'],'target':item['target']})
            continue
        evidence = item.get('evidence', [])
        if not evidence:
            findings.append({'id':item['id'],'severity':'error','fix':'Supply reviewed evidence files with sha256; status alone is not implementation.'})
        for record in evidence:
            path = (root / record['path']).resolve()
            valid = root.resolve() in path.parents and path.is_file()
            if not valid or hashlib.sha256(path.read_bytes()).hexdigest() != record.get('sha256'):
                findings.append({'id':item['id'],'severity':'error','fix':'Revalidate changed implementation evidence and update its reviewed digest.'})
    return findings

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--production', action='store_true')
    args = parser.parse_args()
    findings = inspect()
    report = {'production_ready':not findings,'findings':findings,'limit':'Evidence hashes detect changes, not semantic correctness or authenticated approval.'}
    print(json.dumps(report, indent=2))
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary,'a') as stream:
            stream.write('## Graphic novel capability report\n\n')
            stream.write('Production ready: ' + str(not findings) + '\n\n')
            for item in findings:
                stream.write('- ' + item['id'] + ': ' + item['fix'] + '\n')
    return 1 if any(item['severity']=='error' for item in findings) or (args.production and findings) else 0

if __name__ == '__main__':
    raise SystemExit(main())
