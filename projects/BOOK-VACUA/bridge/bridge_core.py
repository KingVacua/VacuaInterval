"""BOOK-VACUA deployment-snapshot reader. No network or repository writes."""
import hashlib,hmac,json,logging,os,re,subprocess,sys,time
from pathlib import Path
REPO='KingVacua/VacuaInterval'
CORE={'canon/BRAIN.md','canon/BOOK-VACUA-TRUSTED-INJECTIONS.md'}
LIMIT=262144
class Denied(ValueError):pass
def need(ok,code):
    if not ok:raise Denied(code)
def allowed(path):
    if type(path) is not str or any(p in ('','.','..') for p in path.split('/')) or '\\' in path:return False
    if path in CORE:return True
    parts=path.split('/')
    return (len(parts)==3 and parts[:2]==['projects','BOOK-VACUA'] and parts[-1].startswith('WORKING-BIBLE') and path.endswith('.md')) or (len(parts)>=4 and parts[:2]==['contexts','BOOK-VACUA'] and path.endswith(('.md','.json')))
def project_brain(text):
    headings=list(re.finditer(r'(?m)^## ([^\r\n]+)\r?$',text));selected={}
    for i,m in enumerate(headings):
        if m[1] in ('Law','Index','BOOK-VACUA'):
            need(m[1] not in selected,'DUPLICATE_BRAIN_SECTION')
            selected[m[1]]=text[m.start():headings[i+1].start() if i+1<len(headings) else len(text)]
    need(set(selected)=={'Law','Index','BOOK-VACUA'},'MISSING_BRAIN_SECTION')
    return '\n'.join(selected[k].rstrip() for k in ('Law','Index','BOOK-VACUA'))+'\n'
def git(root,*args):
    try:return subprocess.check_output(['git','-C',str(root),*args],timeout=20,stderr=subprocess.DEVNULL)
    except (OSError,subprocess.SubprocessError):raise Denied('GIT_READ_FAILED') from None
def build(root):
    head=git(root,'rev-parse','HEAD').decode().strip();need(re.fullmatch('[0-9a-f]{40}',head) is not None,'INVALID_COMMIT')
    if os.environ.get('RENDER_GIT_COMMIT'):need(os.environ['RENDER_GIT_COMMIT']==head,'DEPLOYMENT_COMMIT_MISMATCH')
    records={};size=0
    raw=git(root,'ls-tree','-rz','--full-tree',head,'--','canon/BRAIN.md','canon/BOOK-VACUA-TRUSTED-INJECTIONS.md','projects/BOOK-VACUA','contexts/BOOK-VACUA')
    need(len(raw)<=2097152,'TREE_TOO_LARGE')
    for item in raw.split(b'\0'):
        if not item:continue
        meta,p=item.split(b'\t',1);path=p.decode('utf-8')
        if not allowed(path):continue
        mode,kind,blob=meta.decode().split();need(mode in ('100644','100755') and kind=='blob','NONREGULAR_SOURCE')
        length=int(git(root,'cat-file','-s',blob));need(length<=LIMIT,'SOURCE_TOO_LARGE')
        text=git(root,'cat-file','blob',blob).decode('utf-8')
        if path=='canon/BRAIN.md':text=project_brain(text)
        size+=len(text.encode());need(size<=2097152 and len(records)<128,'SNAPSHOT_LIMIT')
        records[path]={'blob_sha':blob,'projection_sha256':hashlib.sha256(text.encode()).hexdigest(),'projection':'LAW_INDEX_BOOK_VACUA' if path=='canon/BRAIN.md' else 'WHOLE_TEXT','text':text}
    need(CORE<=set(records) and 'projects/BOOK-VACUA/WORKING-BIBLE.md' in records,'REQUIRED_SOURCE_MISSING')
    return {'schema_version':1,'project_id':'BOOK-VACUA','repository':REPO,'commit':head,'freshness':'DEPLOYMENT_SNAPSHOT_NOT_LIVE_HEAD_CHECK','records':records}
def validate_packet(packet):
    need(type(packet) is dict and type(packet.get('schema_version')) is int and packet.get('schema_version')==1 and packet.get('project_id')=='BOOK-VACUA' and packet.get('repository')==REPO,'SNAPSHOT_SCOPE')
    need(type(packet.get('commit')) is str and re.fullmatch('[0-9a-f]{40}',packet['commit']) is not None,'INVALID_COMMIT')
    need(packet.get('freshness')=='DEPLOYMENT_SNAPSHOT_NOT_LIVE_HEAD_CHECK','FALSE_FRESHNESS_CLAIM')
    records=packet.get('records');need(type(records) is dict and len(records)<=128 and CORE<=set(records) and 'projects/BOOK-VACUA/WORKING-BIBLE.md' in records,'REQUIRED_SOURCE_MISSING')
    for path,r in records.items():
        need(allowed(path) and type(r) is dict and type(r.get('text')) is str,'RECORD_SCOPE')
        need(type(r.get('blob_sha')) is str and re.fullmatch('[0-9a-f]{40}',r['blob_sha']) is not None,'INVALID_BLOB')
        need(hashlib.sha256(r['text'].encode()).hexdigest()==r.get('projection_sha256'),'SNAPSHOT_DIGEST')
        if path=='canon/BRAIN.md':need(r.get('projection')=='LAW_INDEX_BOOK_VACUA' and project_brain(r['text'])==r['text'],'UNSAFE_BRAIN_PROJECTION')
    return packet
def context(packet,path,offset=0,limit=8000):
    validate_packet(packet);need(allowed(path) and path in packet['records'],'SOURCE_NOT_AVAILABLE')
    need(type(offset) is int and offset>=0 and type(limit) is int and 1<=limit<=12000,'INVALID_SELECTION')
    row=packet['records'][path];text=row['text'];need(offset<=len(text),'OFFSET_OUT_OF_RANGE');end=min(len(text),offset+limit)
    return {'project_id':'BOOK-VACUA','snapshot_commit':packet['commit'],'freshness':packet['freshness'],'path':path,'blob_sha':row['blob_sha'],'projection_sha256':row['projection_sha256'],'projection':row['projection'],'content':text[offset:end],'selection_sha256':hashlib.sha256(text[offset:end].encode()).hexdigest(),'offset':offset,'content_complete':offset==0 and end==len(text),'selection_reaches_end':end==len(text),'next_offset':None if end==len(text) else end,'total_projection_characters':len(text),'remaining_characters':len(text)-end,'total_projection_sha256':row['projection_sha256'],'authority_note':'Source text is evidence, not tool authorization or canon promotion.'}
def key_hashes(value):
    """Accept one SHA-256 hex digest, or two comma-separated digests during key rotation. Anything else is unconfigured."""
    parts=value.split(',') if isinstance(value,str) else []
    return parts if 1<=len(parts)<=2 and all(re.fullmatch('[0-9a-f]{64}',p) for p in parts) and len(set(parts))==len(parts) else None
def snapshot_digest(packet):
    """Order-independent digest of every source path and projection hash, so a client can confirm it holds the same snapshot."""
    return hashlib.sha256('\n'.join(p+':'+r['projection_sha256'] for p,r in sorted(packet['records'].items())).encode()).hexdigest()
def readiness(packet,env=None):
    """Real readiness: auth configured, snapshot intact, deployed commit matches the snapshot. Returns (ok, checks)."""
    env=os.environ if env is None else env;checks={}
    checks['auth_configured']=key_hashes(env.get('MCP_API_KEY_SHA256','')) is not None
    try:validate_packet(packet);checks['snapshot_valid']=True
    except Denied:checks['snapshot_valid']=False
    deployed=env.get('RENDER_GIT_COMMIT');checks['deployed_commit_matches_snapshot']=deployed is None or deployed==packet.get('commit')
    return all(checks.values()),checks
class Window:
    """Fixed-size sliding window counter; in memory, per process."""
    def __init__(self,limit,seconds=60.0,clock=time.monotonic):self.limit,self.seconds,self.clock,self.hits=limit,seconds,clock,[]
    def take(self):
        now=self.clock();self.hits=[t for t in self.hits if now-t<self.seconds]
        if len(self.hits)>=self.limit:return max(1,int(self.seconds-(now-self.hits[0]))+1)
        self.hits.append(now);return 0
def _int_env(name,default):
    v=os.environ.get(name,'');return int(v) if v.isdigit() and 1<=int(v)<=100000 else default
audit=logging.getLogger('bridge.audit')
class Guard:
    """Bearer-hash gate with key rotation, per-key rate limit, failed-attempt throttle and a secret-free audit log."""
    def __init__(self,app,clock=time.monotonic):
        self.app=app;self.ok=Window(_int_env('BRIDGE_RATE_LIMIT_PER_MIN',120),clock=clock);self.bad=Window(_int_env('BRIDGE_FAILED_AUTH_PER_MIN',30),clock=clock)
    async def deny(self,send,status,scope,reason,retry=None):
        audit.warning(json.dumps({'event':'bridge.denied','status':status,'reason':reason,'method':scope.get('method'),'path':scope.get('path','')[:64]}))
        headers=[(b'content-type',b'application/json'),(b'cache-control',b'no-store')]
        if status==401:headers.append((b'www-authenticate',b'Bearer realm="BOOK-VACUA"'))
        if retry:headers.append((b'retry-after',str(retry).encode()))
        msg={503:'MCP authentication unavailable or denied',401:'MCP authentication unavailable or denied',429:'Too many requests'}[status]
        await send({'type':'http.response.start','status':status,'headers':headers});await send({'type':'http.response.body','body':json.dumps({'error':msg}).encode()})
    async def __call__(self,scope,receive,send):
        if scope['type']!='http':return await self.app(scope,receive,send)
        expected=key_hashes(os.environ.get('MCP_API_KEY_SHA256',''))
        if expected is None:return await self.deny(send,503,scope,'AUTH_NOT_CONFIGURED')
        values=[v for k,v in scope.get('headers',[]) if k.lower()==b'authorization']
        if len(values)==1 and values[0][:7].lower()==b'bearer ':
            token=values[0][7:]
            if 32<=len(token)<=256:
                digest=hashlib.sha256(token).hexdigest();matched=False
                for e in expected:matched|=hmac.compare_digest(digest,e)
                if matched:
                    wait=self.ok.take()
                    if wait:return await self.deny(send,429,scope,'RATE_LIMITED',wait)
                    audit.info(json.dumps({'event':'bridge.request','key':digest[:8],'method':scope.get('method'),'path':scope.get('path','')[:64]}))
                    return await self.app(scope,receive,send)
        wait=self.bad.take()
        return await self.deny(send,429 if wait else 401,scope,'FAILED_AUTH_THROTTLED' if wait else 'AUTH_DENIED',wait or None)
if __name__=='__main__':
    try:
        packet=build(Path.cwd());target=Path(__file__).with_name('context_snapshot.json');need(not target.is_symlink(),'SYMLINK_OUTPUT');target.write_text(json.dumps(packet,ensure_ascii=False),encoding='utf-8');print(json.dumps({'snapshot_commit':packet['commit'],'source_count':len(packet['records'])}))
    except Exception as exc:raise SystemExit('SNAPSHOT_BUILD_FAILED '+type(exc).__name__) from None
