"""Exact-plan PR proposals. Never updates main, merges, approves, or changes settings.
Requires sibling approved_repair.py. CLI uses REPAIR_TOKEN and Actions context.
"""
import base64
import hashlib
import json
import os
import re
import subprocess
import urllib.error
from pathlib import Path
from urllib.parse import urlencode
import approved_repair as core

class Blocked(ValueError):
    pass

def need(condition, reason):
    if not condition:
        raise Blocked(reason)

def sha(value):
    need(isinstance(value,str) and re.fullmatch('[0-9a-f]{40}',value), 'Invalid SHA')
    return value

def blob_sha(text):
    b=text.encode('utf-8')
    return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()

def save(path,data):
    p=Path(path);tmp=p.with_name(p.name+'.tmp')
    need(not p.is_symlink() and not tmp.is_symlink(),'Unsafe receipt')
    with open(tmp,'x',encoding='utf-8') as f:
        json.dump(data,f,indent=2,sort_keys=True);f.flush();os.fsync(f.fileno())
    os.replace(tmp,p)

class GuardedAPI:
    """Defense-in-depth endpoint allowlist; no write retries or alternate methods."""
    def __init__(self,transport,plan,digest):
        self.transport=transport;self.plan=plan;self.digest=digest
        self.branch='book-vacua/repair/'+plan['base_commit']+'/'+digest
        self.phase='validated';self.tree=None;self.commit=None
        self.blobs={}
    def read(self,path):
        need(not path.startswith('/') and '..' not in path and '://' not in path,'Unsafe path')
        return self.transport.call(path)
    def post(self,path,data):
        if path=='git/blobs':
            need(data.get('encoding')=='utf-8' and set(data)=={'encoding','content'}
                 and data['content'] in [c['content'] for c in self.plan['changes']], 'Invalid blob')
        elif path=='git/trees':
            need(set(data)=={'base_tree','tree'},'Invalid tree payload')
            expected=[{'path':c['path'],'mode':'100644','type':'blob','sha':self.blobs[c['path']]}
                      for c in self.plan['changes']]
            need(data['tree']==expected,'Invalid tree changes')
        elif path=='git/commits':
            need(set(data)=={'message','tree','parents'} and data['tree']==self.tree
                 and self.tree is not None and data['parents']==[self.plan['base_commit']]
                 and data['message']=='Propose BOOK-VACUA repair '+self.digest,'Invalid commit')
        elif path=='git/refs':
            need(data=={'ref':'refs/heads/'+self.branch,'sha':self.commit}
                 and self.commit is not None,'Invalid branch')
        elif path=='pulls':
            need(set(data)=={'title','body','head','base','draft'} and data['head']==self.branch
                 and data['base']=='main' and data['draft'] is True,'Invalid PR')
        else:
            raise Blocked('Write endpoint prohibited')
        self.phase='write_intent:'+path
        save('approved-repair-pr-checkpoint.json',{'phase':self.phase,'branch':self.branch,
             'base_commit':self.plan['base_commit'],'plan_sha256':self.digest})
        result=self.transport.call(path,data)
        self.phase='write_returned:'+path
        return result

def optional(api,path):
    try:return api.read(path)
    except urllib.error.HTTPError as e:
        if e.code==404:return None
        raise

def main_sha(api):return sha(api.read('git/ref/heads/main')['object']['sha'])

def branch_head(api):
    r=optional(api,'git/ref/heads/'+api.branch)
    if r is None:return None
    need(r['ref']=='refs/heads/'+api.branch and r['object']['type']=='commit','Invalid ref')
    return sha(r['object']['sha'])

def leaves(api,tree):
    r=api.read('git/trees/'+sha(tree)+'?recursive=1')
    need(r.get('truncated') is False and isinstance(r.get('tree'),list)
         and len(r['tree'])<=100000,'Incomplete tree')
    result={};seen=set()
    for e in r['tree']:
        need(e['path'] not in seen,'Duplicate tree path');seen.add(e['path'])
        if e['type']!='tree':result[e['path']]=(e['type'],e['mode'],sha(e['sha']))
    return result

def verify_commit(api,head):
    p=api.plan;r=api.read('git/commits/'+sha(head))
    need([x['sha'] for x in r['parents']]==[p['base_commit']],'Commit parents differ')
    need(r['message']=='Propose BOOK-VACUA repair '+api.digest,'Commit message differs')
    base=api.read('git/commits/'+p['base_commit'])
    old=leaves(api,base['tree']['sha']);new=leaves(api,r['tree']['sha']);expected=dict(old)
    for c in p['changes']:
        need(old.get(c['path'],(None,None,None))[2]==c['before_blob'],'Base blob differs')
        b=blob_sha(c['content']);expected[c['path']]=('blob','100644',b)
        record=api.read('git/blobs/'+b)
        need(record.get('encoding')=='base64','Invalid blob encoding')
        raw=base64.b64decode(''.join(record['content'].split()),validate=True)
        need(hashlib.sha256(raw).hexdigest()==c['after_sha256'],'Blob contents differ')
    need(new==expected and new!=old,'Unexpected tree or no-op')

def find_pr(api):
    q=urlencode({'state':'all','base':'main','head':core.REPO.split('/')[0]+':'+api.branch,
                 'per_page':100})
    r=api.read('pulls?'+q)
    need(isinstance(r,list) and len(r)<=1,'Ambiguous PR discovery')
    return r[0] if r else None

def verify_pr(api,candidate,head):
    number=candidate['number'];need(type(number) is int and number>0,'Invalid PR number')
    r=api.read('pulls/'+str(number))
    need(r['state']=='open' and not r.get('merged',False),'Closed or merged PR')
    need(r['base']['ref']=='main' and r['base']['repo']['full_name']==core.REPO
         and r['head']['ref']==api.branch and r['head']['repo']['full_name']==core.REPO
         and r['head']['sha']==head,'PR differs')
    url='https://github.com/'+core.REPO+'/pull/'+str(number)
    need(r['html_url']==url,'Unexpected PR URL')
    return number,url

def propose(transport,raw,digest,documents,blobs):
    # Pure validation occurs before constructing or calling the transport wrapper.
    plan=core.parse_plan(raw,digest)
    core.validate_documents(plan,documents,blobs)
    api=GuardedAPI(transport,plan,digest);base=plan['base_commit']
    current=main_sha(api);head=branch_head(api)
    need(current==base or head is not None,'Stale approved base')
    if head is None:
        base_tree=sha(api.read('git/commits/'+base)['tree']['sha'])
        entries=[]
        for c in plan['changes']:
            b=sha(api.post('git/blobs',{'content':c['content'],'encoding':'utf-8'})['sha'])
            need(b==blob_sha(c['content']),'Blob SHA mismatch')
            api.blobs[c['path']]=b
            entries.append({'path':c['path'],'mode':'100644','type':'blob','sha':b})
        api.tree=sha(api.post('git/trees',{'base_tree':base_tree,'tree':entries})['sha'])
        api.commit=sha(api.post('git/commits',{'message':'Propose BOOK-VACUA repair '+digest,
                          'tree':api.tree,'parents':[base]})['sha'])
        head=api.commit;verify_commit(api,head)
        need(main_sha(api)==base,'Main advanced before branch creation')
        try:api.post('git/refs',{'ref':'refs/heads/'+api.branch,'sha':head})
        except Exception:
            need(branch_head(api)==head,'Branch publication outcome unverified')
    need(branch_head(api)==head,'Branch moved')
    verify_commit(api,head);pr=find_pr(api)
    if pr is None:
        need(main_sha(api)==base,'Main advanced before PR creation')
        body=('Exact repair proposal; not applied or merged.\n\nPlan: '+digest
              +'\nBase: '+base+'\nHead: '+head+'\nReview and CI remain required.')
        try:pr=api.post('pulls',{'title':'BOOK-VACUA repair '+digest[:12],
                     'body':body,'head':api.branch,'base':'main','draft':True})
        except Exception:
            pr=find_pr(api);need(pr is not None,'PR publication outcome unverified')
    number,url=verify_pr(api,pr,head)
    need(branch_head(api)==head,'Branch moved during verification')
    current=main_sha(api)
    return {'status':'proposal_verified' if current==base else 'proposal_verified_base_advanced',
            'repository':core.REPO,'base_commit':base,'head_commit':head,'branch':api.branch,
            'plan_sha256':digest,'pull_request_number':number,'pull_request_url':url,
            'current_main_at_check':current,'paths':sorted(c['path'] for c in plan['changes']),
            'main_update_attempted':False,'merge_attempted':False,
            'scope':'Open proposal verified at check; no current-main content assertion'}

def load_inputs():
    need(os.environ.get('GITHUB_REPOSITORY')==core.REPO,'Wrong repository')
    need(os.environ.get('GITHUB_EVENT_NAME')=='workflow_dispatch','Manual dispatch required')
    need(os.environ.get('GITHUB_REF')=='refs/heads/main','Wrong ref')
    need(os.environ.get('GITHUB_ACTOR_ID')==str(core.OWNER_ID),'Unauthorized actor')
    need(os.environ.get('GITHUB_RUN_ATTEMPT')=='1','Rerun prohibited')
    checkout=sha(os.environ.get('GITHUB_SHA',''))
    need(subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()==checkout,
         'Checkout mismatch')
    path=Path(os.environ['GITHUB_EVENT_PATH'])
    need(not path.is_symlink() and path.is_file() and path.stat().st_size<=2000000,
         'Unsafe event')
    event=json.loads(path.read_text(encoding='utf-8'),object_pairs_hook=core.unique_object)
    need(event['sender']['id']==core.OWNER_ID and event['repository']['full_name']==core.REPO,
         'Unauthorized event')
    raw=event['inputs']['repair_plan'];digest=event['inputs']['plan_sha256']
    plan=core.parse_plan(raw,digest)
    docs={p:subprocess.check_output(['git','show',plan['base_commit']+':'+p],
          text=True,encoding='utf-8') for p in core.ALLOWED}
    blobs={p:subprocess.check_output(['git','rev-parse',plan['base_commit']+':'+p],
           text=True,encoding='utf-8').strip() for p in core.ALLOWED}
    return raw,digest,docs,blobs

def main():
    for name in ('approved-repair-pr-report.json','approved-repair-pr-checkpoint.json'):
        p=Path(name);tmp=p.with_name(p.name+'.tmp')
        if p.exists() or p.is_symlink() or tmp.exists() or tmp.is_symlink():
            print('{"status":"blocked_existing_local_receipt"}');return 1
    report={'status':'blocked_or_outcome_unverified','main_update_attempted':False,
            'merge_attempted':False,'action':'Inspect remote state; do not blindly retry writes.'}
    try:
        raw,digest,docs,blobs=load_inputs()
        token=os.environ.get('REPAIR_TOKEN','');need(bool(token),'Missing token')
        report.update(plan_sha256=digest,base_commit=json.loads(raw)['base_commit'])
        report=propose(core.API(token),raw,digest,docs,blobs)
    except Exception as exc:report['error_type']=type(exc).__name__
    try:save('approved-repair-pr-report.json',report)
    except Exception:
        print('{"status":"receipt_write_failed","remote_changes_may_exist":true}');return 1
    print(json.dumps(report,sort_keys=True))
    return 0 if report['status']=='proposal_verified' else 1

if __name__=='__main__':raise SystemExit(main())
