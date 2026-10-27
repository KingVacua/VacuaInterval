"""Apply exact owner-dispatched BOOK-VACUA repair plans; no autonomous fixes."""
import argparse
import hashlib
import json
import os
import re
import urllib.request
from pathlib import Path
from document_checks import BRAIN, BIBLE, inspect

REPO = 'KingVacua/VacuaInterval'
OWNER_ID = 331126179
ALLOWED = {BRAIN,BIBLE}

def text_hash(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()

def unique_object(pairs):
    result={}
    for k,v in pairs:
        if k in result: raise ValueError('Duplicate JSON field')
        result[k]=v
    return result

def parse_plan(raw,expected_hash):
    if not isinstance(raw,str) or len(raw.encode())>1000000:
        raise ValueError('Plan exceeds limit')
    if not re.fullmatch(r'[0-9a-f]{64}',expected_hash) or text_hash(raw)!=expected_hash:
        raise ValueError('Approved plan digest mismatch')
    plan=json.loads(raw,object_pairs_hook=unique_object)
    if set(plan)!={'version','project','base_commit','changes'} or type(plan['version']) is not int or plan['version']!=1 or plan['project']!='BOOK-VACUA':
        raise ValueError('Invalid plan envelope')
    if not re.fullmatch(r'[0-9a-f]{40}',plan['base_commit']): raise ValueError('Invalid base commit')
    if not isinstance(plan['changes'],list) or not 1<=len(plan['changes'])<=2: raise ValueError('Invalid changes')
    paths=set()
    for item in plan['changes']:
        if set(item)!={'path','before_blob','after_sha256','content'}: raise ValueError('Invalid change shape')
        path=item['path']
        if path not in ALLOWED or path in paths: raise ValueError('Disallowed or duplicate path')
        paths.add(path)
        if not re.fullmatch(r'[0-9a-f]{40}',item['before_blob']): raise ValueError('Invalid before blob')
        if not isinstance(item['content'],str) or len(item['content'].encode())>500000: raise ValueError('Invalid content')
        if item['after_sha256']!=text_hash(item['content']): raise ValueError('After digest mismatch')
    return plan

def validate_documents(plan,old_documents,blobs):
    new=dict(old_documents)
    for item in plan['changes']:
        if blobs[item['path']]!=item['before_blob']: raise ValueError('Stale file blob')
        new[item['path']]=item['content']
    if all(new[path]==old_documents[path] for path in ALLOWED): raise ValueError('No-op plan')
    findings=inspect(old_documents[BRAIN],new[BRAIN],old_documents[BIBLE],new[BIBLE])
    if any(x['severity']=='error' for x in findings): raise ValueError('Structural gate rejected plan')
    return new,findings

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

class API:
    def __init__(self,token):
        self.token=token;self.opener=urllib.request.build_opener(NoRedirect())
    def call(self,path,data=None,method=None):
        encoded=None if data is None else json.dumps(data).encode()
        req=urllib.request.Request('https://api.github.com/repos/'+REPO+'/'+path,data=encoded,
            method=method or ('GET' if data is None else 'POST'),
            headers={'Authorization':'Bearer '+self.token,'Accept':'application/vnd.github+json',
                     'Content-Type':'application/json','X-GitHub-Api-Version':'2022-11-28'})
        with self.opener.open(req,timeout=30) as response:
            raw=response.read(8000001)
        if len(raw)>8000000: raise ValueError('API response too large')
        return json.loads(raw)


def publish(api,plan,plan_hash,old_documents,blobs):
    new,findings=validate_documents(plan,old_documents,blobs)
    base=plan['base_commit']
    if api.call('git/ref/heads/main')['object']['sha']!=base: raise ValueError('Stale approved base; renew approval')
    tree_base=api.call('git/commits/'+base)['tree']['sha']
    entries=[]
    for item in plan['changes']:
        blob=api.call('git/blobs',{'content':item['content'],'encoding':'utf-8'})['sha']
        entries.append({'path':item['path'],'mode':'100644','type':'blob','sha':blob})
    tree=api.call('git/trees',{'base_tree':tree_base,'tree':entries})['sha']
    commit=api.call('git/commits',{'message':'Apply approved BOOK-VACUA repair '+plan_hash,
                                 'tree':tree,'parents':[base]})['sha']
    # Single-parent commit + force:false prevents replacing a concurrent main update.
    api.call('git/refs/heads/main',{'sha':commit,'force':False},method='PATCH')
    # Verify committed blob bytes; do not report all-or-nothing rollback on failure.
    import base64
    for item in plan['changes']:
        blob=api.call('git/blobs/'+next(e['sha'] for e in entries if e['path']==item['path']))
        content=base64.b64decode(blob['content']).decode('utf-8')
        if text_hash(content)!=item['after_sha256']: raise ValueError('Saved blob verification failed')
    saved=api.call('git/commits/'+commit)
    if saved['tree']['sha']!=tree or [p['sha'] for p in saved['parents']]!=[base]:
        raise ValueError('Commit read-back mismatch')
    current=api.call('git/ref/heads/main')['object']['sha']
    return dict(status='saved_verified_at_check' if current==commit else 'saved_verified_main_advanced',
                commit=commit,current_main=current,plan_sha256=plan_hash,
                paths=sorted(x['path'] for x in plan['changes']),findings=findings)


def main():
    report={'status':'blocked','note':'Failure after ref update may mean saved_unverified; inspect main before retry.'}
    try:
        if (os.environ.get('GITHUB_REPOSITORY')!=REPO or os.environ.get('GITHUB_REF')!='refs/heads/main'
            or os.environ.get('GITHUB_EVENT_NAME')!='workflow_dispatch'
            or os.environ.get('GITHUB_ACTOR_ID')!=str(OWNER_ID)
            or os.environ.get('GITHUB_RUN_ATTEMPT')!='1'):
            raise ValueError('Unauthorized execution context or rerun')
        event=json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text())
        if event['sender']['id']!=OWNER_ID: raise ValueError('Unauthorized approver')
        inputs=event['inputs'];raw=inputs['repair_plan'];plan_hash=inputs['plan_sha256']
        plan=parse_plan(raw,plan_hash)
        import subprocess
        if subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()!=os.environ['GITHUB_SHA']:
            raise ValueError('Untrusted checkout')
        # Read exact approved base from Git, never run code supplied in the plan.
        docs={path:subprocess.check_output(['git','show',plan['base_commit']+':'+path],text=True) for path in ALLOWED}
        blobs={path:subprocess.check_output(['git','rev-parse',plan['base_commit']+':'+path],text=True).strip() for path in ALLOWED}
        report=publish(API(os.environ['REPAIR_TOKEN']),plan,plan_hash,docs,blobs)
    except Exception as exc:
        report['error_type']=type(exc).__name__
    Path('approved-repair-report.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report))
    return 0 if report['status'].startswith('saved_verified') else 1

if __name__=='__main__': raise SystemExit(main())
