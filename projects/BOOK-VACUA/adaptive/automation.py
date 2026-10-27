"""BOOK-VACUA bounded adaptive pipeline. Repository reads and local artifacts only."""
import datetime, hashlib, json, os, re, subprocess, sys, urllib.request
from pathlib import Path
REPO='KingVacua/VacuaInterval'
WORKFLOW='book-vacua-adaptive.yml'
EXACT={'main:canon/BRAIN.md':'brain','main:canon/BOOK-VACUA-TRUSTED-INJECTIONS.md':'policy',
'main:projects/BOOK-VACUA/WORKING-BIBLE.md':'bible',
'book-vacua/memory-bank:BOOK_VACUA_SESSION_ANCHOR.md':'policy',
'book-vacua/memory-bank:Book_of_Vacua_Perplexity_Session_Instructions.md':'policy'}
ROUTES={'brain':['REFRESH_REVISION_INDEX','REQUEST_REASSESSMENT'],'bible':['REFRESH_REVISION_INDEX','REQUEST_CONTINUITY_REVIEW'],
'policy':['REFRESH_REVISION_INDEX','REQUEST_POLICY_REVIEW'],'context':['REFRESH_REVISION_INDEX'],
'record':['REFRESH_REVISION_INDEX','REQUEST_TEMPLATE_REVIEW'],'template':['REQUEST_TEMPLATE_MIGRATION'],
'handoff':['REFRESH_REVISION_INDEX'],'extension':['PROPOSE_WORKFLOW_EXTENSION']}
def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True)
def digest(x):return hashlib.sha256(canonical(x).encode()).hexdigest()
def sha(value):return isinstance(value,str) and bool(re.fullmatch('[0-9a-f]{40}',value))
def category(sid):
    if not isinstance(sid,str) or '\\' in sid or sid.count(':')!=1:raise ValueError('Invalid source ID')
    ref,path=sid.split(':')
    if any(p in ('','.','..') for p in path.split('/')):raise ValueError('Unsafe source path')
    if sid in EXACT:return EXACT[sid]
    if ref=='main' and path.startswith('contexts/BOOK-VACUA/'):return 'context'
    if ref=='main' and path.startswith('projects/BOOK-VACUA/'):
        if '/adaptive/' in path:return 'extension'
        if '/templates/' in path:return 'template'
        if '/records/' in path:return 'record'
        return 'extension'
    if ref=='main' and path.startswith('handoffs/BOOK-VACUA/'):return 'handoff'
    raise PermissionError('Source outside authorized scope')
def validate(m):
    if not isinstance(m,dict) or type(m.get('schema_version')) is not int or m.get('schema_version')!=1 or m.get('project_id')!='BOOK-VACUA' or m.get('kind')!='FILE_REVISION_METADATA':raise ValueError('Invalid manifest envelope')
    rows=m.get('manifest')
    if not isinstance(rows,list) or len(rows)>500:raise ValueError('Invalid manifest size')
    out={}
    for row in rows:
        if not isinstance(row,dict) or set(row)!={'source_id','selected_content_blob_sha'}:raise ValueError('Invalid manifest row')
        sid=row['source_id'];category(sid)
        if not sha(row['selected_content_blob_sha']) or sid in out:raise ValueError('Invalid/duplicate source revision')
        out[sid]=row['selected_content_blob_sha']
    return out

def plan(previous,current):
    now=validate(current);old={} if previous is None else validate(previous);tasks=[]
    if previous is not None:
        for sid in sorted(set(old)|set(now)):
            if old.get(sid)==now.get(sid):continue
            event='ADDED' if sid not in old else 'REMOVED' if sid not in now else 'CHANGED'
            for operation in (['REQUEST_REMOVAL_REVIEW'] if event=='REMOVED' else ROUTES[category(sid)]):
                t={'source_id':sid,'before':old.get(sid),'after':now.get(sid),'event':event,'operation':operation,
                   'status':'DERIVED_INDEX_READY' if operation=='REFRESH_REVISION_INDEX' else 'OPEN_PROPOSAL',
                   'external_effect':False,'canon_approved':False}
                t['task_id']=digest(t);tasks.append(t)
    return {'schema_version':1,'project_id':'BOOK-VACUA','baseline':'FIRST_OBSERVATION' if previous is None else 'COMPARED',
            'tasks':tasks,'workflows_enabled':False,'canon_modified':False}
def bounded_json(path):
    path=Path(path)
    if path.is_symlink():raise ValueError('Symlink input denied')
    with path.open('rb') as f:raw=f.read(1048577)
    if len(raw)>1048576:raise ValueError('JSON exceeds 1 MiB')
    return json.loads(raw)
def git(root,*args):
    return subprocess.check_output(['git','-C',str(root),*args],timeout=30)
def collect(main,support):
    rows=[];commits={}
    for root,ref in ((Path(main),'main'),(Path(support),'book-vacua/memory-bank')):
        commits[ref]=git(root,'rev-parse','HEAD').decode().strip()
        if not sha(commits[ref]):raise ValueError('Invalid source commit')
        for entry in git(root,'ls-tree','-rz','--full-tree','HEAD').split(b'\0'):
            if not entry:continue
            meta,path=entry.split(b'\t',1);mode,kind,revision=meta.decode().split();path=path.decode('utf-8')
            sid=ref+':'+path
            try:category(sid)
            except PermissionError:continue
            if not path.endswith(('.md','.json')):continue
            if mode not in ('100644','100755') or kind!='blob':raise ValueError('Nonregular source denied')
            rows.append({'source_id':sid,'selected_content_blob_sha':revision})
    m={'schema_version':1,'project_id':'BOOK-VACUA','kind':'FILE_REVISION_METADATA','source_commits':commits,
       'manifest':sorted(rows,key=lambda r:r['source_id'])}
    index=validate(m)
    if not set(EXACT)<=set(index):raise ValueError('Required anchor source missing')
    return m
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise ValueError('Unexpected API redirect')
def api(path):
    req=urllib.request.Request('https://api.github.com/repos/'+REPO+path,headers={'Authorization':'Bearer '+os.environ['GH_READ_TOKEN'],
        'Accept':'application/vnd.github+json','User-Agent':'BOOK-VACUA-adaptive/1'})
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=20) as response:
        raw=response.read(1048577)
    if len(raw)>1048576:raise ValueError('API response too large')
    return json.loads(raw)
def discover_baseline():
    if os.environ.get('GITHUB_REPOSITORY')!=REPO:raise PermissionError('Wrong repository')
    runs=api('/actions/workflows/'+WORKFLOW+'/runs?branch=main&status=success&per_page=30')
    selected=None
    for run in runs['workflow_runs']:
        if str(run['id'])==os.environ.get('GITHUB_RUN_ID'):continue
        if run.get('head_branch')!='main' or run.get('head_repository',{}).get('full_name')!=REPO:continue
        if run.get('event') not in ('push','schedule','workflow_dispatch'):continue
        if run.get('path')!='.github/workflows/'+WORKFLOW:continue
        if not sha(run.get('head_sha')):raise ValueError('Invalid baseline commit')
        artifacts=api('/actions/runs/'+str(int(run['id']))+'/artifacts?per_page=100')['artifacts']
        matches=[a for a in artifacts if a['name']=='book-vacua-adaptive-state' and not a['expired']]
        if len(matches)!=1:raise ValueError('Successful baseline artifact missing/expired/ambiguous; recovery required')
        if matches[0]['size_in_bytes']>4194304:raise ValueError('Baseline artifact too large')
        selected=str(int(run['id']));break
    if selected is None and runs.get('total_count',0)>0:raise ValueError('No trusted baseline in bounded search')
    with open(os.environ['GITHUB_OUTPUT'],'a') as f:
        f.write('baseline_run='+ (selected or '')+'\n')
        f.write('has_baseline='+('true' if selected else 'false')+'\n')

def write(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,indent=2),encoding='utf-8')
def run(main,support,baseline,out):
    out=Path(out)
    for root in (Path(main).resolve(),Path(support).resolve()):
        if out.resolve()==root or out.resolve().is_relative_to(root):raise ValueError('Output cannot be inside source checkouts')
    if out.exists():raise ValueError('Output already exists')
    current=collect(main,support)
    previous=None if baseline=='-' else bounded_json(baseline)
    result=plan(previous,current)
    write(out/'manifest.json',current);write(out/'plan.json',result)
    write(out/'revision-index.json',validate(current))
    write(out/'status.json',{'project_id':'BOOK-VACUA','phase':'DERIVED_OUTPUTS_READY_TESTS_PENDING',
        'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'task_count':len(result['tasks']),
        'proposal_count':sum(t['status']=='OPEN_PROPOSAL' for t in result['tasks']),
        'main_commit':current['source_commits']['main'],'support_commit':current['source_commits']['book-vacua/memory-bank'],
        'baseline':result['baseline'],'hosted_tests':'PENDING','canon_modified':False})
def finalize(out,outcome):
    if outcome not in ('success','failure','cancelled','skipped'):raise ValueError('Invalid test outcome')
    status=bounded_json(Path(out)/'status.json');status['hosted_tests']=outcome.upper()
    status['phase']='COMPLETE' if outcome=='success' else 'BLOCKED'
    write(Path(out)/'status.json',status)
    summary=os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary,'a') as f:
            f.write('## BOOK-VACUA adaptive status\n\nPhase: '+status['phase']+'\n\nTasks: '+str(status['task_count'])+'; proposals: '+str(status['proposal_count'])+'\n\nNo canon writes or workflow activation.\n')
if __name__=='__main__':
    if sys.argv[1:]==['discover']:discover_baseline()
    elif len(sys.argv)==6 and sys.argv[1]=='run':run(*sys.argv[2:])
    elif len(sys.argv)==4 and sys.argv[1]=='finalize':finalize(*sys.argv[2:])
    else:raise SystemExit('Usage: automation.py discover | run MAIN SUPPORT BASELINE|- OUT | finalize OUT OUTCOME')
