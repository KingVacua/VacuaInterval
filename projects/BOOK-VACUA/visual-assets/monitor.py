import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote

BASE = Path('projects/BOOK-VACUA')
EXTENSIONS = {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.svg', '.pdf'}

def audit(root, registry):
    root = root.resolve()
    base = (root / BASE).resolve()
    issues = []
    records = registry.get('assets', [])
    ids = set()
    registered = set()
    for a in records:
        aid = a.get('id', '')
        if not aid or aid in ids:
            issues.append({'type':'invalid_or_duplicate_id', 'asset':aid})
        ids.add(aid)
        if a.get('status') != 'saved_verified':
            issues.append({'type':'pending_asset', 'asset':aid})
            continue
        raw = a.get('path', '')
        path = (root / raw).resolve()
        if not path.is_relative_to(base) or not path.is_file():
            issues.append({'type':'missing_or_unsafe_asset', 'asset':aid})
            continue
        registered.add(path)
        if hashlib.sha256(path.read_bytes()).hexdigest() != a.get('sha256'):
            issues.append({'type':'checksum_mismatch', 'asset':aid})
        links = a.get('linked_records', [])
        if not links:
            issues.append({'type':'unlinked_asset', 'asset':aid})
        for record in links:
            doc = (root / record).resolve()
            if not doc.is_relative_to(base) or not doc.is_file():
                issues.append({'type':'missing_linked_record', 'asset':aid, 'record':record})
                continue
            targets = image_targets(doc, root, base)
            if path not in targets:
                issues.append({'type':'missing_image_reference', 'asset':aid, 'record':record})
    for path in base.rglob('*'):
        if path.is_file() and path.suffix.lower() in EXTENSIONS:
            if not path.resolve().is_relative_to(base):
                issues.append({'type':'unsafe_symlink', 'path':str(path.relative_to(root))})
            elif path.resolve() not in registered:
                issues.append({'type':'unregistered_visual', 'path':str(path.relative_to(root))})
    for doc in base.rglob('*.md'):
        if not doc.resolve().is_relative_to(base):
            continue
        for target in image_targets(doc, root, base):
            if not target.is_relative_to(base) or not target.is_file():
                issues.append({'type':'broken_or_out_of_scope_image', 'record':str(doc.relative_to(root))})
    return {'scope':str(BASE), 'records':len(records), 'findings':issues,
            'limitations':['Only repository files are checked, not chat sessions.',
            'Simple inline Markdown image links only; HTML and reference-style images need a later parser.',
            'Placement correctness requires editorial review. No files are repaired automatically.']}

def image_targets(doc, root, base):
    targets = set()
    text = doc.read_text(encoding='utf-8', errors='replace')
    for raw in re.findall(r'!\[[^\]]*\]\(([^\s)]+)\)', text):
        if raw.startswith(('https://','http://','data:','#')):
            continue
        raw = unquote(raw.split('#')[0].split('?')[0])
        targets.add(((root / raw.lstrip('/')) if raw.startswith('/') else (doc.parent / raw)).resolve())
    return targets

def find(registry, query):
    words = query.casefold().split()
    return [a for a in registry.get('assets',[]) if all(w in json.dumps(a).casefold() for w in words)]

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',default='.')
    parser.add_argument('--registry',default=str(BASE/'visual-assets/registry.json'))
    parser.add_argument('--find')
    parser.add_argument('--report',default='visual-audit-report.json')
    args=parser.parse_args()
    root=Path(args.root)
    registry=json.loads((root/args.registry).read_text())
    if args.find is not None:
        print(json.dumps(find(registry,args.find),indent=2)); return
    report=audit(root,registry)
    Path(args.report).write_text(json.dumps(report,indent=2))
    print(json.dumps({'records':report['records'],'findings':len(report['findings'])}))
    sys.exit(1 if report['findings'] else 0)

if __name__=='__main__':main()
