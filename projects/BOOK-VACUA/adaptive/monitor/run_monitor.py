"""Independent BOOK-VACUA Actions observer; no GitHub write endpoints."""
import datetime as dt, hashlib, hmac, ipaddress, json, os, random, re, socket, sqlite3, sys, time
import urllib.request as ur
from urllib.error import HTTPError
from urllib.parse import urlparse, urlencode
from pathlib import Path
REPO='KingVacua/VacuaInterval'
WORKFLOWS=('book-vacua-adaptive.yml','book-vacua-reconciliation.yml','book-vacua-approved-repair.yml','book-vacua-run-monitor-tests.yml')
BAD={'failure','timed_out','startup_failure','action_required','cancelled','stale'}
def stamp(t=None):return dt.datetime.fromtimestamp(time.time() if t is None else t,dt.timezone.utc).isoformat()
def epoch(s):return dt.datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
def redact(s):
    for k in ('GH_MONITOR_TOKEN','ALERT_WEBHOOK_URL','ALERT_HMAC_KEY'):
        v=os.environ.get(k,'')
        if v:s=s.replace(v,'[REDACTED]')
    s=re.sub(r'\x1b\[[0-9;]*[A-Za-z]','',s)
    s=re.sub(r'(?i)(authorization\s*[:=]\s*|bearer\s+)\S+',r'\1[REDACTED]',s)
    s=re.sub(r'\b(?:gh[pousr]_[A-Za-z0-9_]+|github_pat_[A-Za-z0-9_]+)\b','[REDACTED]',s)
    return re.sub(r'https?://\S+','[URL REDACTED]',s)
def traces(text):
    lines=redact(text).splitlines();hits=[]
    for i,line in enumerate(lines):
        if re.search(r'Traceback \(most recent|##\[error\]|\b(?:AssertionError|ImportError|ModuleNotFoundError|TypeError|ValueError|SyntaxError|FAILED|Error:)\b',line):
            hits.append('\n'.join(lines[max(0,i-2):min(len(lines),i+12)]))
    return list(dict.fromkeys(hits))[-5:]
def target(url,host):
    p=urlparse(url)
    if p.scheme!='https' or p.hostname!=host or not host or p.username or p.password or p.fragment or p.port not in (None,443):raise ValueError('Unsafe destination')
    if host=='localhost' or '.' not in host:raise ValueError('Nonpublic destination')
    try:ipaddress.ip_address(host)
    except ValueError:return url
    raise ValueError('Literal IP destination denied')
def public_dns(host):
    addresses=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):raise ValueError('Nonpublic DNS result')
class NoRedirect(ur.HTTPRedirectHandler):
    def redirect_request(self,*a,**k):return None
class RemoteError(Exception):
    def __init__(self,code,retry=60):self.code=code;self.retry=retry;super().__init__('HTTP '+str(code))
def request(url,headers=None,body=None,redirect=False,limit=2097152):
    req=ur.Request(url,data=body,headers=headers or {})
    try:
        response=ur.build_opener(NoRedirect()).open(req,timeout=20)
    except HTTPError as e:
        if redirect and e.code==302:return e.headers['Location']
        retry=60
        try:retry=max(60,int(e.headers.get('Retry-After','0')),int(e.headers.get('X-RateLimit-Reset','0'))-int(time.time()))
        except (TypeError,ValueError):pass
        raise RemoteError(e.code,retry) from None
    with response:
        raw=response.read(limit+1)
    if len(raw)>limit:raise ValueError('Response limit exceeded')
    return raw
class API:
    def __init__(self,token):
        if not token:raise ValueError('GH_MONITOR_TOKEN required')
        self.token=token;self.deadline=0
    def get(self,path,redirect=False):
        if time.monotonic()>self.deadline:raise TimeoutError('Poll deadline exceeded')
        raw=request('https://api.github.com/repos/'+REPO+path,
            {'Authorization':'Bearer '+self.token,'Accept':'application/vnd.github+json','User-Agent':'BOOK-VACUA-monitor/1'},redirect=redirect)
        return raw if redirect else json.loads(raw)
    def pages(self,path,key):
        rows=[]
        for page in range(1,4):
            result=self.get(path+('&' if '?' in path else '?')+'per_page=100&page='+str(page));batch=result[key];rows.extend(batch)
            if len(batch)<100 or len(rows)>=result.get('total_count',10**9):return rows
        raise ValueError('Pagination coverage exceeded; watermark retained')
    def logs(self,job):
        url=self.get('/actions/jobs/'+str(int(job))+'/logs',redirect=True)
        if isinstance(url,bytes):return url.decode('utf-8','replace')
        host=urlparse(url).hostname or ''
        if not any(host.endswith('.'+s) for s in ('blob.core.windows.net','actions.githubusercontent.com','githubusercontent.com')):raise ValueError('Unexpected log host')
        target(url,host);public_dns(host)
        return request(url,limit=2097152).decode('utf-8','replace')
class Store:
    def __init__(self,path):
        self.db=sqlite3.connect(str(path));self.db.execute('PRAGMA journal_mode=WAL')
        self.db.executescript('CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY,v TEXT NOT NULL); CREATE TABLE IF NOT EXISTS alerts(k TEXT PRIMARY KEY,body TEXT NOT NULL,attempts INTEGER NOT NULL DEFAULT 0,due REAL NOT NULL DEFAULT 0,sent REAL);')
        try:
            with self.db:self.db.execute('ALTER TABLE alerts ADD COLUMN dead REAL')
        except sqlite3.OperationalError:pass
    def get(self,k,default=None):
        r=self.db.execute('SELECT v FROM kv WHERE k=?',(k,)).fetchone();return json.loads(r[0]) if r else default
    def set(self,k,v):
        with self.db:self.db.execute('INSERT INTO kv VALUES (?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v',(k,json.dumps(v)))
    def queue(self,key,payload):
        payload={'schema_version':1,'repository':REPO,'alert_id':key,**payload}
        with self.db:self.db.execute('INSERT OR IGNORE INTO alerts(k,body) VALUES (?,?)',(key,json.dumps(payload,sort_keys=True,separators=(',',':'))))
    def pending(self):return self.db.execute('SELECT COUNT(*) FROM alerts WHERE sent IS NULL AND dead IS NULL').fetchone()[0]
    def dead_letters(self):return [r[0] for r in self.db.execute('SELECT k FROM alerts WHERE dead IS NOT NULL ORDER BY k')]
    def deliver(self,sender,now=None):
        now=time.time() if now is None else now
        for key,body,n in self.db.execute('SELECT k,body,attempts FROM alerts WHERE sent IS NULL AND dead IS NULL AND due<=? ORDER BY due LIMIT 20',(now,)).fetchall():
            try:sender(key,body.encode())
            except Exception as exc:
                if getattr(exc,'permanent',False) or n+1>=MAX_DELIVERY_ATTEMPTS:
                    with self.db:self.db.execute('UPDATE alerts SET attempts=attempts+1,dead=? WHERE k=?',(now,key))
                    continue
                delay=max(getattr(exc,'retry',0),min(3600,30*2**min(n,7)))+random.uniform(0,5)
                with self.db:self.db.execute('UPDATE alerts SET attempts=attempts+1,due=? WHERE k=?',(now+delay,key))
            else:
                with self.db:self.db.execute('UPDATE alerts SET sent=?,attempts=attempts+1 WHERE k=?',(now,key))
MAX_DELIVERY_ATTEMPTS=12
def signing_key(env=None):
    k=(os.environ if env is None else env).get('ALERT_HMAC_KEY','')
    if len(k)<32:raise ValueError('ALERT_HMAC_KEY must be at least 32 characters')
    return k
def webhook(key,body):
    url=os.environ.get('ALERT_WEBHOOK_URL','');host=os.environ.get('ALERT_WEBHOOK_HOST','');secret=signing_key()
    target(url,host);public_dns(host);ts=str(int(time.time()))
    signature=hmac.new(secret.encode(),ts.encode()+b'.'+body,hashlib.sha256).hexdigest()
    request(url,{'Content-Type':'application/json','Idempotency-Key':key,'X-Monitor-Timestamp':ts,'X-Monitor-Signature':'sha256='+signature},body,limit=65536)
class Monitor:
    def __init__(self,api,store):self.api=api;self.store=store
    def check(self,run):
        rid=int(run['id']);attempt=int(run.get('run_attempt',1));key=str(rid)+':'+str(attempt)
        if run.get('head_repository',{}).get('full_name')!=REPO:raise ValueError('Foreign source repository')
        if run.get('head_branch')!='main':raise ValueError('Foreign branch')
        status=run['status'];conclusion=run.get('conclusion')
        if status!='completed':
            age=time.time()-epoch(run.get('run_started_at') or run['created_at'])
            if age>1800:self.store.queue(key+':STUCK',{'kind':'STUCK_RUN','run_id':rid,'attempt':attempt,'status':status})
            return
        if conclusion in BAD:
            alertkey=key+':'+conclusion
            if self.store.get('inspected:'+alertkey):return
            jobs=self.api.pages('/actions/runs/'+str(rid)+'/attempts/'+str(attempt)+'/jobs','jobs');findings=[]
            for job in jobs:
                if job.get('conclusion') not in BAD:continue
                entry={'job_id':int(job['id']),'conclusion':job['conclusion']}
                try:
                    excerpts=traces(self.api.logs(job['id']));entry['trace_matches']=len(excerpts)
                    entry['log_status']='PARSED'
                    if os.environ.get('INCLUDE_REDACTED_EXCERPTS')=='1':entry['excerpts']=[s[:2000] for s in excerpts]
                except Exception:entry['log_status']='UNAVAILABLE_OR_LIMITED'
                findings.append(entry)
            self.store.queue(alertkey,{'kind':'BUILD_FAILED','run_id':rid,'attempt':attempt,'conclusion':conclusion,'jobs':findings,'logs_excluded_by_default':True})
            self.store.set('inspected:'+alertkey,True)
        if conclusion=='success' and run.get('path')=='.github/workflows/book-vacua-adaptive.yml':
            artifacts=self.api.pages('/actions/runs/'+str(rid)+'/artifacts','artifacts')
            found=[a for a in artifacts if a.get('name')=='book-vacua-adaptive-state' and not a.get('expired')]
            if len(found)!=1:self.store.queue(key+':BASELINE',{'kind':'MISSING_BASELINE_ARTIFACT','run_id':rid,'attempt':attempt})
    def poll(self):
        self.api.deadline=time.monotonic()+120;latest={};observed=time.time()
        for name in WORKFLOWS:
            since=self.store.get('since:'+name,observed-86400)-300
            query=urlencode({'branch':'main','created':'>='+stamp(since)})
            runs=self.api.pages('/actions/workflows/'+name+'/runs?'+query,'workflow_runs')
            for run in runs:self.check(run)
            # Always fetch latest independently: no recent run is not a green result.
            recent=self.api.get('/actions/workflows/'+name+'/runs?branch=main&per_page=1')['workflow_runs']
            if recent:self.check(recent[0])
            latest[name]=({k:recent[0].get(k) for k in ('id','run_attempt','status','conclusion','head_sha','created_at','updated_at')} if recent else {'status':'NO_RUN'})
            if name=='book-vacua-adaptive.yml' and (not recent or observed-epoch(recent[0]['created_at'])>1800):
                self.store.queue('STALE:'+name+':'+str(int(observed//1800)),{'kind':'STALE_WORKFLOW','workflow':name})
            # Keep in-flight runs in future windows instead of losing long-running jobs.
            active=[epoch(r['created_at']) for r in runs+recent if r.get('status')!='completed']
            self.store.set('since:'+name,min([observed]+active))
        self.store.set('last_ok',stamp(observed))
        self.store.queue('HEARTBEAT:'+str(int(observed//900)),{'kind':'MONITOR_HEARTBEAT','observed_at':stamp(observed)})
        return latest

def snapshot(path,value):
    path=Path(path);temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps(value,indent=2));temporary.replace(path)
def main():
    if sys.version_info<(3,10):raise SystemExit('Python 3.10+ required')
    state=Path(os.environ.get('MONITOR_STATE_DIR','monitor-state'));state.mkdir(parents=True,exist_ok=True)
    os.chmod(state,0o700)
    # Exclusive Linux process lock: one poller/delivery owner per durable database.
    import fcntl
    lock=(state/'worker.lock').open('w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    api=API(os.environ.get('GH_MONITOR_TOKEN',''));store=Store(state/'monitor.sqlite3');monitor=Monitor(api,store)
    interval=max(15,int(os.environ.get('POLL_SECONDS','60')))
    while True:
        delay=interval;status={'repository':REPO,'observed_at':stamp(),'latest':store.get('latest',{})}
        try:
            latest=monitor.poll();store.set('latest',latest);status.update(phase='POLL_OK',latest=latest)
        except Exception as exc:
            status['phase']='DEGRADED';status['error_class']=type(exc).__name__
            delay=max(delay,getattr(exc,'retry',60))
            store.queue('MONITOR_ERROR:'+str(int(time.time()//1800)),{'kind':'MONITOR_ERROR','error_class':type(exc).__name__,'http_status':getattr(exc,'code',None)})
        store.deliver(webhook)
        status.update(last_successful_poll=store.get('last_ok'),pending_alerts=store.pending())
        snapshot(state/'status.json',status)
        print(json.dumps({'phase':status['phase'],'pending_alerts':status['pending_alerts']}),flush=True)
        if '--once' in sys.argv:return 0 if status['phase']=='POLL_OK' and not store.pending() else 1
        time.sleep(delay+random.uniform(0,3))
if __name__=='__main__':sys.exit(main())
