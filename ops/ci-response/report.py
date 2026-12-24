"""Destination-bound incident executor. Trusted reviewed main code is the authority."""
import hashlib
import http.client
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import socket
import ssl
import urllib.parse

REPO = 'KingVacua/VacuaInterval'
PREFIX = 'repos/' + REPO + '/'
HOST = 'api.github.com'
BOT = 'github-actions[bot]'
ROOT = Path(__file__).resolve().parents[2]
POLICY = Path(__file__).with_name('destination-policy.json')
WATCHED = {'ci-response-check.yml', 'project-retry-safe-ci.yml', 'project-security-scan.yml'}
SUPPORT = ['same-issue-intent-comments', 'response-output', 'actions-response-artifact-14-days']

class Denied(ValueError):
    pass

class Unknown(RuntimeError):
    """A mutation may have happened. Reconcile, never blindly resend."""


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def policy():
    if POLICY.is_symlink():
        raise Denied('symlink policy')
    p = json.loads(POLICY.read_text())
    if (set(p) != {'version','enabled','repository','repository_id','owner_id','issue_number','mode','supporting_sinks'}
            or p['version'] != 1 or p['enabled'] is not True or p['repository'] != REPO
            or any(type(p[k]) is not int or p[k]<=0 for k in ('repository_id','owner_id','issue_number'))
            or p['mode'] != 'github-issue-comments-only' or p['supporting_sinks'] != SUPPORT):
        raise Denied('destination policy disabled or invalid')
    if (os.getenv('GH_REPO') != REPO or os.getenv('GITHUB_REPOSITORY') != REPO
            or os.getenv('GITHUB_REF') != 'refs/heads/main'
            or os.getenv('GITHUB_EVENT_NAME') not in {'schedule','workflow_dispatch'}
            or not re.fullmatch('[0-9a-f]{40}', os.getenv('GITHUB_SHA',''))):
        raise Denied('execution context mismatch')
    if os.getenv('GH_HOST', 'github.com') != 'github.com':
        raise Denied('GitHub host override')
    if any(os.getenv(k) for k in ('SLACK_BOT_TOKEN','SLACK_CHANNEL','WEBHOOK_URL','WEBHOOK_SECRET','INCIDENT_ASSIGNEE')):
        raise Denied('unapproved fan-out configuration; clear it before activation')
    return p


class Connection(http.client.HTTPSConnection):
    """Pin the validated public IP; TLS still verifies api.github.com."""
    def connect(self):
        addresses = {x[4][0] for x in socket.getaddrinfo(HOST,443,type=socket.SOCK_STREAM)}
        if not addresses or any(not ipaddress.ip_address(a).is_global or ipaddress.ip_address(a).is_multicast for a in addresses):
            raise Denied('non-public GitHub resolution')
        raw = socket.create_connection((sorted(addresses)[0],443), timeout=20)
        try:
            context = ssl.create_default_context()
            context.minimum_version = ssl.TLSVersion.TLSv1_2
            self.sock = context.wrap_socket(raw,server_hostname=HOST)
        except BaseException:
            raw.close()
            raise


def route(path, method, p):
    if path==PREFIX[:-1] and method=='GET':
        return
    if not isinstance(path,str) or not path.startswith(PREFIX) or any(c in path for c in '#\\\r\n'):
        raise Denied('off-target route')
    parsed = urllib.parse.urlsplit(path)
    if parsed.scheme or parsed.netloc or '%' in parsed.path or '..' in parsed.path:
        raise Denied('noncanonical route')
    tail = parsed.path[len(PREFIX):]
    issue = p['issue_number']
    if method == 'POST':
        if tail != f'issues/{issue}/comments' or parsed.query:
            raise Denied('unapproved mutation')
        return
    if method != 'GET':
        raise Denied('unapproved method')
    read = (tail in {'actions/workflows',f'issues/{issue}',f'issues/{issue}/comments'}
            or re.fullmatch(r'actions/runs/[1-9][0-9]*(?:/attempts/[1-9][0-9]*/jobs)?',tail)
            or re.fullmatch(r'issues/comments/[1-9][0-9]*',tail)
            or any(tail == f'actions/workflows/{name}/runs' for name in WATCHED))
    query = urllib.parse.parse_qs(parsed.query,keep_blank_values=True,strict_parsing=True)
    if not read or set(query)-{'page','per_page','branch','status','created'} or any(len(v)!=1 for v in query.values()):
        raise Denied('unapproved read')
    for key,values in query.items():
        v=values[0]
        if ((key in {'page','per_page'} and (not v.isdigit() or not 1<=int(v)<=1000 or (key=='per_page' and int(v)>100)))
                or (key=='branch' and v!='main') or (key=='status' and v!='completed')
                or (key=='created' and not re.fullmatch(r'>=\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ',v))):
            raise Denied('invalid query')


def permit(path, body):
    p=policy()
    route(path,'POST',p)
    return digest([digest(p),os.environ['GITHUB_SHA'],path,'POST',body])


def api(path, method='GET', body=None, authorization=None):
    p=policy()
    route(path,method,p)
    if method=='GET' and body is not None:
        raise Denied('GET body')
    if method=='POST' and (not isinstance(body,dict) or set(body)!={'body'}
            or not isinstance(body['body'],str) or len(body['body'])>20000
            or authorization!=permit(path,body)):
        raise Denied('payload or authorization drift')
    if method=='POST':
        identity=api(PREFIX[:-1])
        if (identity.get('id')!=p['repository_id'] or identity.get('owner',{}).get('id')!=p['owner_id']
                or identity.get('full_name')!=REPO):
            raise Denied('repository or owner identity drift')
        if p!=policy() or authorization!=permit(path,body):
            raise Denied('authorization changed during identity lookup')
    token=os.getenv('GH_TOKEN','')
    if not token or '\r' in token or '\n' in token:
        raise Denied('missing or invalid credential')
    conn=Connection(HOST,timeout=20)
    try:
        conn.request(method,'/'+path,body=canonical(body).encode() if body is not None else None,
                     headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json',
                              'Content-Type':'application/json','User-Agent':'VacuaInterval-destination-executor',
                              'X-GitHub-Api-Version':'2022-11-28'})
        response=conn.getresponse()
        if response.status != (201 if method=='POST' else 200):
            raise RuntimeError('unexpected GitHub response; no redirect followed')
        raw=response.read(2_000_001)
        if len(raw)>2_000_000:
            raise RuntimeError('response limit')
        return json.loads(raw)
    except Exception:
        if method=='POST':
            raise Unknown('mutation outcome unverified; reconcile destination') from None
        raise RuntimeError('GitHub read failed') from None
    finally:
        conn.close()


def external(url, body, headers=None):
    raise Denied('external delivery is not authorized')


def pages(path, key=None):
    result=[]
    for page in range(1,1001):
        data=api(f'{path}{"&" if "?" in path else "?"}per_page=100&page={page}')
        batch=data[key] if key else data
        if not isinstance(batch,list):
            raise Denied('invalid listing')
        result.extend(batch)
        if len(batch)<100:
            return result
    raise Denied('pagination limit; no incomplete reconciliation')


def evidence(name, value):
    """Open the fixed directory without following symlinks; replace entries atomically."""
    if not re.fullmatch(r'[a-z0-9-]+\.json',name):
        raise Denied('invalid evidence name')
    root=ROOT/'response-output'
    root.mkdir(exist_ok=True)
    directory=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    temp='.'+secrets.token_hex(16)
    try:
        fd=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=directory)
        with os.fdopen(fd,'w') as stream:
            stream.write(canonical(value)+'\n');stream.flush();os.fsync(stream.fileno())
        os.replace(temp,name,src_dir_fd=directory,dst_dir_fd=directory)
    finally:
        try: os.unlink(temp,dir_fd=directory)
        except FileNotFoundError: pass
        os.close(directory)


def verify_comment(comment, body, issue):
    if (type(comment.get('id')) is not int or comment['id']<=0 or comment.get('body')!=body
            or comment.get('issue_url')!=f'https://{HOST}/{PREFIX}issues/{issue}'
            or comment.get('user',{}).get('login')!=BOT):
        raise Unknown('destination receipt mismatch')
    return comment['id']


def process(run):
    p=policy(); snapshot=digest(p); issue=p['issue_number']
    rid=run.get('id'); attempt=run.get('run_attempt')
    if type(rid) is not int or rid<=0 or type(attempt) is not int or attempt<=0:
        raise Denied('invalid source identity')
    current=api(f'{PREFIX}actions/runs/{rid}')
    fields=('id','run_attempt','head_sha','conclusion','path','head_branch','event','status')
    if any(run.get(k)!=current.get(k) for k in fields):
        raise Denied('source revision drift')
    if (current.get('status')!='completed' or current.get('conclusion') not in {'failure','timed_out'}
            or current.get('head_branch')!='main' or current.get('event') not in {'push','schedule','workflow_dispatch'}
            or current.get('head_repository',{}).get('full_name')!=REPO
            or current.get('path','').split('@')[0] not in {'.github/workflows/'+n for n in WATCHED}
            or not re.fullmatch('[0-9a-f]{40}',current.get('head_sha',''))):
        raise Denied('ineligible source')
    target=api(f'{PREFIX}issues/{issue}')
    if (target.get('number')!=issue or 'pull_request' in target or target.get('state')!='open'
            or target.get('url')!=f'https://{HOST}/{PREFIX}issues/{issue}'):
        raise Denied('destination issue mismatch, closed, or PR')
    event={'run_id':rid,'attempt':attempt,'sha':current['head_sha'],'conclusion':current['conclusion']}
    key=digest([REPO,issue,event])
    intent=f'<!-- vacua-intent:{key} -->'
    result=f'<!-- vacua-result:{key} -->'
    body=result+'\nCI failure: '+canonical(event)+f'\nhttps://github.com/{REPO}/actions/runs/{rid}'
    comments=pages(f'{PREFIX}issues/{issue}/comments')
    results=[c for c in comments if c.get('user',{}).get('login')==BOT and result in c.get('body','')]
    if len(results)>1:
        raise Unknown('duplicate results require operator reconciliation')
    if results:
        cid=verify_comment(results[0],body,issue)
        evidence(key+'.json',{'state':'VERIFIED','operation':key,'comment_id':cid})
        return 'VERIFIED'
    if any(c.get('user',{}).get('login')==BOT and intent in c.get('body','') for c in comments):
        evidence(key+'.json',{'state':'UNKNOWN','operation':key})
        raise Unknown('prior intent without verified result; operator reconciliation required')
    endpoint=f'{PREFIX}issues/{issue}/comments'
    def send(text):
        if digest(policy())!=snapshot:
            raise Denied('policy changed during operation')
        fresh=api(f'{PREFIX}actions/runs/{rid}')
        if any(fresh.get(k)!=current.get(k) for k in fields):
            raise Denied('source changed before mutation')
        payload={'body':text}
        response=api(endpoint,'POST',payload,authorization=permit(endpoint,payload))
        cid=verify_comment(response,text,issue)
        verify_comment(api(f'{PREFIX}issues/comments/{cid}'),text,issue)
        return cid
    evidence(key+'.json',{'state':'PREPARED','operation':key,'policy_digest':snapshot,'payload_digest':digest(body)})
    try:
        send(intent+'\n'+canonical({'policy_digest':snapshot,'payload_digest':digest(body)}))
        cid=send(body)
    except (Exception,SystemExit):
        evidence(key+'.json',{'state':'UNKNOWN','operation':key})
        raise Unknown('delivery unverified; do not blindly resend') from None
    evidence(key+'.json',{'state':'VERIFIED','operation':key,'comment_id':cid})
    return 'VERIFIED'


def main():
    policy()
    process(json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text())['workflow_run'])

if __name__=='__main__':
    main()
