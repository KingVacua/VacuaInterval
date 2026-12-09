"""Revision-aware BOOK-VACUA review gate: metadata only, no external writes."""
import hashlib,json,re,subprocess,sys
from pathlib import Path
CORE={'canon/BRAIN.md','canon/BOOK-VACUA-TRUSTED-INJECTIONS.md','projects/BOOK-VACUA/WORKING-BIBLE.md'}
ROOMS={'characters','scenes','sources','visual','patches','canon','conflicts'}
class Blocked(ValueError):pass
def require(ok,code):
    if not ok:raise Blocked(code)
def sha(s):return type(s) is str and re.fullmatch('[0-9a-f]{40}',s) is not None
def safe(p):return type(p) is str and '\\' not in p and all(x not in ('','.','..') for x in p.split('/'))
def in_scope(p,review):
    require(safe(p),'UNSAFE_PATH')
    if p in CORE:return True
    parts=p.split('/')
    if len(parts)==3 and parts[:2]==['projects','BOOK-VACUA'] and p.endswith(('.md','.json')):return True
    return len(parts)>=4 and parts[:2]==['contexts','BOOK-VACUA'] and parts[2] in ROOMS and p.endswith(('.md','.json')) and parts[-1]!='README.md' and p!=review

INTAKE_ROOMS={'characters','scenes','sources','visual','patches'}
INTAKE_MAX_FILES=25;INTAKE_MAX_BYTES=262144
STATUS_LINE=re.compile(r'^Status:[ \t]*(?:OPEN|PROPOSED|DRAFT)\b(.*)$')
OVERRIDE_LINE=re.compile(r'^(?:Supersedes|Overrides|Replaces|Resolves):',re.I)
def intake_ok(p,text):
    """True only for a new .md that declares itself OPEN/PROPOSED/DRAFT working material and overrides nothing."""
    parts=p.split('/')
    if p in CORE or not p.endswith('.md'):return False
    root_doc=len(parts)==3 and parts[:2]==['projects','BOOK-VACUA']
    room_doc=len(parts)>=4 and parts[:2]==['contexts','BOOK-VACUA'] and parts[2] in INTAKE_ROOMS
    if not (root_doc or room_doc):return False
    lines=text.splitlines();status=[m for m in map(STATUS_LINE.match,lines[:40]) if m]
    if len(status)!=1 or re.search(r'(?<!not )\bLOCKED\b',status[0].group(1)):return False
    return not any(OVERRIDE_LINE.match(l) for l in lines)

def reader(root):
    def read(blob):
        require(sha(blob),'INVALID_REVISION');require(int(git(root,'cat-file','-s',blob))<=INTAKE_MAX_BYTES,'INTAKE_TOO_LARGE')
        return git(root,'cat-file','blob',blob)
    return read

def validate(c):
    require(type(c) is dict and set(c)=={'schema_version','project_id','review_path','review_blob','source_commit','scope_complete','sources','findings'},'REGISTRY_FIELDS')
    require(type(c['schema_version']) is int and c['schema_version']==1 and c['project_id']=='BOOK-VACUA','REGISTRY_VERSION')
    require(safe(c['review_path']) and c['review_path'].startswith('contexts/BOOK-VACUA/conflicts/') and c['review_path'].endswith('.md'),'REVIEW_SCOPE')
    require(sha(c['review_blob']) and sha(c['source_commit']),'INVALID_REVISION')
    require(c['scope_complete'] is False,'V1_REVIEW_IS_PARTIAL')
    require(type(c['sources']) is dict and CORE<=set(c['sources']) and len(c['sources'])<=1000,'SOURCE_REGISTRY')
    for path,revision in c['sources'].items():require(in_scope(path,c['review_path']) and sha(revision),'SOURCE_SCOPE_OR_REVISION')
    require(type(c['findings']) is list and 1<=len(c['findings'])<=100,'FINDING_COUNT');seen=set()
    for f in c['findings']:
        require(type(f) is dict and set(f)=={'id','editorial_status','dependencies'},'FINDING_FIELDS')
        require(type(f['id']) is str and re.fullmatch('C[0-9]{2}',f['id']) is not None and f['id'] not in seen,'FINDING_ID');seen.add(f['id'])
        require(f['editorial_status']=='OPEN','UNVERIFIED_RESOLUTION_DENIED')
        deps=f['dependencies'];require(type(deps) is list and bool(deps) and all(type(p) is str and p in c['sources'] for p in deps),'DEPENDENCIES')
        require(len(deps)==len(set(deps)),'DUPLICATE_DEPENDENCY')
    return c

def pairs(items):
    out={}
    for k,v in items:require(k not in out,'DUPLICATE_JSON_KEY');out[k]=v
    return out
def registry(path):
    require(not any(p.is_symlink() for p in [path,*path.parents]),'SYMLINK_REGISTRY')
    with path.open('rb') as f:raw=f.read(65537)
    require(len(raw)<=65536,'REGISTRY_TOO_LARGE')
    try:return validate(json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda _:(_ for _ in ()).throw(Blocked('NONFINITE_JSON'))))
    except (UnicodeError,json.JSONDecodeError):raise Blocked('INVALID_JSON') from None

def git(root,*args):
    try:return subprocess.check_output(['git','-C',str(root),*args],stderr=subprocess.DEVNULL,timeout=20)
    except (subprocess.SubprocessError,OSError):raise Blocked('GIT_READ_FAILED') from None

def tree(root,ref):
    require(sha(ref),'INVALID_REVISION');rows={}
    raw=git(root,'ls-tree','-rz','--full-tree',ref,'--','canon/BRAIN.md','canon/BOOK-VACUA-TRUSTED-INJECTIONS.md','projects/BOOK-VACUA','contexts/BOOK-VACUA')
    require(len(raw)<=2097152,'TREE_LIMIT')
    for entry in raw.split(b'\0'):
        if not entry:continue
        meta,path=entry.split(b'\t',1);mode,kind,revision=meta.decode().split();path=path.decode('utf-8')
        rows[path]={'blob':revision,'regular':mode in ('100644','100755') and kind=='blob'}
    return rows

def evaluate(c,before,now,head,read=None):
    validate(c);require(sha(head),'INVALID_HEAD')
    for path,expected in c['sources'].items():
        row=before.get(path);require(row is not None and row['regular'] and row['blob']==expected,'BASELINE_SOURCE_MISMATCH')
    source_before={p:r for p,r in before.items() if in_scope(p,c['review_path'])}
    source_now={p:r for p,r in now.items() if in_scope(p,c['review_path'])}
    require(len(source_now)<=1000,'SOURCE_LIMIT')
    require(all(r['regular'] for r in source_before.values()) and all(r['regular'] for r in source_now.values()),'NONREGULAR_SOURCE')
    review=now.get(c['review_path']);require(review is not None and review['regular'] and review['blob']==c['review_blob'],'REVIEW_MISSING_OR_MODIFIED')
    added=sorted(set(source_now)-set(source_before));removed=sorted(set(source_before)-set(source_now))
    changed=sorted(p for p in set(source_before)&set(source_now) if source_before[p]['blob']!=source_now[p]['blob'])
    def intake(p):
        try:return read is not None and intake_ok(p,read(source_now[p]['blob']).decode('utf-8'))
        except (UnicodeError,Blocked,OSError,ValueError):return False
    eligible=[p for p in added if intake(p)];held=eligible[:INTAKE_MAX_FILES];blocking=[p for p in added if p not in held]
    missing=sorted(set(c['sources'])-set(source_now));affected=set(changed+removed);findings=[]
    policy_changed=bool(affected & CORE)
    for f in c['findings']:
        reasons=[]
        if blocking:reasons.append('NEW_SOURCE_COVERAGE_REQUIRED')
        if policy_changed:reasons.append('CORE_SOURCE_CHANGED')
        if affected & set(f['dependencies']):reasons.append('DEPENDENCY_CHANGED_OR_REMOVED')
        state='REASSESSMENT_REQUIRED' if reasons else 'PENDING_COVERAGE' if held else 'CURRENT_WITHIN_DECLARED_SCOPE'
        if held:reasons.append('NEW_SOURCE_INTAKE_PENDING')
        task={'finding_id':f['id'],'editorial_status':'OPEN','freshness':state,'reasons':reasons}
        task['task_id']=hashlib.sha256(json.dumps({'review':c['review_blob'],'finding':f['id'],'added':{p:source_now[p]['blob'] for p in added},'removed':{p:source_before[p]['blob'] for p in removed},'changed':{p:source_now[p]['blob'] for p in changed}},sort_keys=True,separators=(',',':')).encode()).hexdigest();findings.append(task)
    status='BLOCKED_MISSING_SOURCE' if missing else 'REASSESSMENT_REQUIRED' if blocking or removed or changed else 'PENDING_COVERAGE' if held else 'CURRENT_WITHIN_DECLARED_SCOPE'
    plan={'source_commit':head,'changed':{p:source_now[p]['blob'] for p in changed},'added':{p:source_now[p]['blob'] for p in added},'removed':removed}
    return {'schema_version':1,'project_id':'BOOK-VACUA','observed_commit':head,'review_path':c['review_path'],'review_blob':c['review_blob'],'review_source_commit':c['source_commit'],'review_scope_complete':False,'status':status,'added_sources':added,'intake_pending_sources':held,'changed_sources':changed,'removed_sources':removed,'missing_registered_sources':missing,'unregistered_sources':sorted(set(source_now)-set(c['sources'])),'plan':plan,'findings':findings,'publication_ready':False,'canon_modified':False,'note':'Freshness is not semantic agreement, source completeness, approval or resolution.'}

def summary_lines(report):
    plan=report.get('plan')
    lines=['## BOOK-VACUA review freshness','','Status: '+str(report.get('status')),'','Publication readiness: not established. Findings remain OPEN.']
    if plan and report.get('status') in ('REASSESSMENT_REQUIRED','BLOCKED_MISSING_SOURCE'):
        for label,items in (('Changed',sorted(plan['changed'])),('Added',sorted(plan['added'])),('Removed',plan['removed'])):
            if items:lines+=['',''+label+' registered sources ('+str(len(items))+', first 20):']+['- '+p for p in items[:20]]
        lines+=['','A reviewed reassessment must advance source_commit to '+plan['source_commit']+' and record these blob revisions in registry.json. Do not re-baseline silently.','Print the exact revision map: python3 projects/BOOK-VACUA/adaptive/review_watch/review_watch.py --plan']
    if report.get('status')=='PENDING_COVERAGE':lines+=['','New intake-eligible files pending coverage: '+str(len(report.get('intake_pending_sources',[])))]
    return lines

def main():
    out=Path('review-watch-report.json')
    try:
        c=registry(Path(__file__).with_name('registry.json'));root=Path.cwd().resolve();head=git(root,'rev-parse','HEAD').decode().strip()
        report=evaluate(c,tree(root,c['source_commit']),tree(root,head),head,reader(root))
        code=0 if report['status'] in ('CURRENT_WITHIN_DECLARED_SCOPE','PENDING_COVERAGE') else 2
    except (Blocked,ValueError,KeyError,TypeError,OSError) as exc:
        report={'project_id':'BOOK-VACUA','status':'BLOCKED','error_code':str(exc) if isinstance(exc,Blocked) else type(exc).__name__,'publication_ready':False,'canon_modified':False};code=1
    require(not out.is_symlink(),'SYMLINK_OUTPUT');out.write_text(json.dumps(report,indent=2)+'\n')
    plan=report.get('plan')
    summary=__import__('os').environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary,'a') as f:f.write('\n'.join(summary_lines(report))+'\n')
    print(json.dumps({'status':report['status'],'publication_ready':False}))
    if '--plan' in sys.argv[1:]:print(json.dumps(plan or {},indent=2,sort_keys=True))
    return code
if __name__=='__main__':sys.exit(main())
