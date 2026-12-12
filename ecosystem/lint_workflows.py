"""Workflow lint: lane guards, timeouts, pinned actions, capability registry coverage.

Report mode never fails; it writes a one-line summary the CI job name can show.
Enforce mode (registry "mode": "enforce", or --strict) exits 1 on any finding.
The registry is set to enforce, so every new workflow must be registered and clean.
"""
import argparse,json,re,sys
from pathlib import Path
SHA=re.compile(r'@[0-9a-f]{40}(\s|$)')
JOB=re.compile(r'^  ([A-Za-z0-9_-]+):\s*$')
def scan(text):
    lines=text.splitlines()
    result={'reusable':bool(re.search(r'^\s*workflow_call:',text,re.M)),'concurrency':bool(re.search(r'^concurrency:',text,re.M)),'permissions':bool(re.search(r'^permissions:',text,re.M)),'target':bool(re.search(r'^\s*pull_request_target:',text,re.M)),'unpinned':[],'jobs_without_timeout':[]}
    for line in lines:
        m=re.match(r'^\s*-?\s*uses:\s*(\S+)',line)
        if m:
            ref=m.group(1)
            if not (ref.startswith('./') or ref.startswith('docker://')) and not SHA.search(ref+' '):
                result['unpinned'].append(ref)
    in_jobs=False;job=None;body={}
    for line in lines:
        if re.match(r'^jobs:\s*$',line):in_jobs=True;continue
        if in_jobs and re.match(r'^\S',line):in_jobs=False
        if not in_jobs:continue
        m=JOB.match(line)
        if m:job=m.group(1);body[job]=[];continue
        if job:body[job].append(line)
    for name,rows in body.items():
        calls=any(r.startswith('    uses:') for r in rows)
        if not calls and not any(r.startswith('    timeout-minutes:') for r in rows):
            result['jobs_without_timeout'].append(name)
    return result
def lint(root,registry):
    files=sorted((Path(root)/'.github'/'workflows').glob('*.yml'))
    known=registry.get('workflows',{})
    counts={'UNREGISTERED':0,'NO_CONCURRENCY':0,'NO_TIMEOUT':0,'UNPINNED':0,'NO_PERMISSIONS':0,'TARGET_TRIGGER':0,'STALE_REGISTRY':0}
    findings=[]
    def add(name,key,detail=''):
        counts[key]+=1;findings.append({'workflow':name,'code':key,'detail':detail})
    for p in files:
        r=scan(p.read_text(encoding='utf-8'))
        if p.name not in known:add(p.name,'UNREGISTERED')
        if not r['reusable'] and not r['concurrency']:add(p.name,'NO_CONCURRENCY')
        if r['jobs_without_timeout']:add(p.name,'NO_TIMEOUT',','.join(r['jobs_without_timeout']))
        if r['unpinned']:add(p.name,'UNPINNED',','.join(r['unpinned'])[:200])
        if not r['permissions']:add(p.name,'NO_PERMISSIONS')
        if r['target']:add(p.name,'TARGET_TRIGGER')
    names={p.name for p in files}
    for n in sorted(known):
        if n not in names:add(n,'STALE_REGISTRY')
    return counts,findings,len(files)
def summary(counts,total):
    bad=';'.join(k+':'+str(v) for k,v in counts.items() if v)
    return ('OK' if not bad else bad)+';WORKFLOWS:'+str(total)
def markdown(line,findings):
    rows=['## Ecosystem lint','','Result: `'+line+'`','']
    if findings:
        rows+=['| Code | Workflow | Detail |','|---|---|---|']
        for f in findings[:100]:
            cell=lambda v:str(v).replace('|','/').replace('\n',' ')[:120]
            rows.append('| '+cell(f['code'])+' | '+cell(f['workflow'])+' | '+cell(f['detail'])+' |')
        if len(findings)>100:rows+=['','Showing 100 of '+str(len(findings))+' findings; the artifact has all of them.']
    else:
        rows.append('No findings.')
    rows+=['','A finding fails the run when the registry mode is enforce, or with --strict. Report mode only lists it.']
    return '\n'.join(rows)+'\n'
def main(argv=None):
    ap=argparse.ArgumentParser()
    ap.add_argument('--root',default='.')
    ap.add_argument('--registry',default='ecosystem/registry.json')
    ap.add_argument('--github-output')
    ap.add_argument('--step-summary')
    ap.add_argument('--report')
    ap.add_argument('--strict',action='store_true')
    a=ap.parse_args(argv)
    registry=json.loads(Path(a.registry).read_text(encoding='utf-8'))
    counts,findings,total=lint(a.root,registry)
    line=summary(counts,total)
    print(line)
    for f in findings[:200]:print(f['code'],f['workflow'],f['detail'])
    if a.report:Path(a.report).write_text(json.dumps({'summary':line,'counts':counts,'findings':findings},indent=2),encoding='utf-8')
    if a.step_summary:
        with open(a.step_summary,'a',encoding='utf-8') as out:out.write(markdown(line,findings))
    if a.github_output:
        with open(a.github_output,'a',encoding='utf-8') as out:out.write('summary='+re.sub(r'[^A-Za-z0-9:;_.-]','',line)+'\n')
    enforce=a.strict or registry.get('mode')=='enforce'
    return 1 if enforce and findings else 0
if __name__=='__main__':sys.exit(main())
