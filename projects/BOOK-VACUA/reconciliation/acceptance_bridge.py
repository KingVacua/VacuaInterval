"""Metadata-only Actions acceptance bridge. Never edits code, canon or services."""
import json
import os
import re
import urllib.request

REPO='KingVacua/VacuaInterval'
TITLE='BOOK-VACUA acceptance evidence (automated)'
MARKER='<!-- book-vacua-acceptance-v1 -->'
MAX_BYTES=2000000

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

class API:
    def __init__(self,token):
        self.token=token;self.opener=urllib.request.build_opener(NoRedirect())
    def call(self,path,data=None,method=None):
        if not isinstance(path,str) or path.startswith('/') or '..' in path or '://' in path:
            raise ValueError('Invalid repository endpoint')
        request=urllib.request.Request('https://api.github.com/repos/'+REPO+'/'+path,
            data=None if data is None else json.dumps(data).encode('utf-8'),
            method=method or ('GET' if data is None else 'POST'),
            headers={'Authorization':'Bearer '+self.token,'Accept':'application/vnd.github+json',
                     'Content-Type':'application/json','X-GitHub-Api-Version':'2022-11-28'})
        with self.opener.open(request,timeout=20) as response:
            raw=response.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:raise ValueError('Response exceeds limit')
        return json.loads(raw) if raw else None

def summarize(head,workflows,runs):
    if not isinstance(head,str) or not re.fullmatch(r'[0-9a-f]{40}',head):raise ValueError('Invalid head')
    if not isinstance(workflows,dict) or not isinstance(runs,dict):raise ValueError('Invalid response')
    ws=workflows['workflows'];rs=runs['workflow_runs']
    if not isinstance(ws,list) or not isinstance(rs,list):raise ValueError('Invalid response lists')
    rows=[]
    for workflow in ws:
        ident=workflow['id'];path=workflow['path']
        if type(ident) is not int or not isinstance(path,str):raise ValueError('Invalid workflow')
        if path=='.github/workflows/book-vacua-acceptance-evidence.yml':continue
        matches=[r for r in rs if r.get('workflow_id')==ident and r.get('head_sha')==head and r.get('head_branch')=='main']
        latest=max(matches,key=lambda r:(r['id'],r.get('run_attempt',1))) if matches else None
        conclusion=latest.get('conclusion') if latest else None
        status='UNOBSERVED_IN_WINDOW'
        if latest:
            if latest.get('status')!='completed':status='IN_PROGRESS'
            elif conclusion=='success':status='PASS'
            elif conclusion in {'failure','timed_out','startup_failure','action_required'}:status='FAIL'
            elif conclusion in {'cancelled','skipped','neutral','stale'}:status='NOT_ACCEPTED'
            else:status='UNKNOWN'
        run_id=latest['id'] if latest else None
        if run_id is not None and type(run_id) is not int:raise ValueError('Invalid run ID')
        rows.append({'workflow':path,'workflow_id':ident,'status':status,'conclusion':conclusion,
                     'run_id':run_id,'run_attempt':latest.get('run_attempt',1) if latest else None,
                     'url':'https://github.com/'+REPO+'/actions/runs/'+str(run_id) if run_id is not None else None})
    counts={key:sum(row['status']==key for row in rows) for key in ('PASS','FAIL','IN_PROGRESS','NOT_ACCEPTED','UNKNOWN','UNOBSERVED_IN_WINDOW')}
    complete=workflows.get('total_count',len(ws))<=len(ws) and runs.get('total_count',len(rs))<=len(rs)
    return {'head_sha':head,'workflows':rows,'counts':counts,'history_complete':complete,
            'scope':'Latest main-branch run attempt per workflow at exact current main; at most 100 workflows and 100 recent runs',
            'acceptance':'INCOMPLETE_EVIDENCE' if not rows or not complete or any(row['status']!='PASS' for row in rows) else 'OBSERVED_WORKFLOWS_PASS',
            'coverage':'NOT_INSPECTED','deployment_receipts':'NOT_INSPECTED',
            'limits':'Run conclusions are not individual test results or proof of restoration. Missing runs are not failed runs. No logs, secrets or artifacts are copied.'}

def enrich(api,report):
    detailed=0
    for row in report['workflows']:
        if row['run_id'] is None:continue
        if detailed>=12:
            row['details']='NOT_INSPECTED_REQUEST_BUDGET';continue
        detailed+=1
        try:
            jobs=api.call('actions/runs/'+str(row['run_id'])+'/jobs?per_page=100')
            row['jobs']=[{'id':j['id'],'name':str(j['name'])[:160],
                          'status':j['status'],'conclusion':j.get('conclusion'),
                          'failed_steps':[str(s['name'])[:160] for s in j.get('steps',[]) if s.get('conclusion')=='failure']}
                         for j in jobs['jobs']]
            row['jobs_complete']=jobs.get('total_count',len(row['jobs']))<=len(row['jobs'])
            artifacts=api.call('actions/runs/'+str(row['run_id'])+'/artifacts?per_page=100')
            row['artifacts']=[{'id':a['id'],'name':str(a['name'])[:160],'expired':a['expired']} for a in artifacts['artifacts']]
            row['artifacts_complete']=artifacts.get('total_count',len(row['artifacts']))<=len(row['artifacts'])
        except Exception as exc:
            row['details_error_type']=type(exc).__name__
    report['detail_limit']=12
    report['details_note']='Latest attempt job summaries and artifact inventory only; no artifact content or logs downloaded. Details may be incomplete.'
    return report

def collect(api):
    head=api.call('git/ref/heads/main')['object']['sha']
    report=summarize(head,api.call('actions/workflows?per_page=100'),api.call('actions/runs?branch=main&per_page=100'))
    report=enrich(api,report)
    after=api.call('git/ref/heads/main')['object']['sha']
    if after!=head:report.update(acceptance='STALE_DURING_COLLECTION',new_main=after)
    report['collector_commit']=os.environ.get('GITHUB_SHA')
    report['collector_run']=os.environ.get('GITHUB_RUN_ID')
    from datetime import datetime,timezone
    report['observed_at']=datetime.now(timezone.utc).isoformat()
    return report

def render(report):
    return MARKER+'\n# Acceptance evidence\n\nMetadata-only snapshot, updated by the Actions bridge. Not a continuous external health monitor.\n\n```json\n'+json.dumps(report,indent=2,ensure_ascii=True)+'\n```\n'

def publish(api,report):
    issues=api.call('issues?creator=github-actions%5Bbot%5D&state=open&per_page=100')
    if not isinstance(issues,list) or len(issues)>=100:raise ValueError('Issue discovery incomplete')
    matches=[i for i in issues if i.get('title')==TITLE and i.get('user',{}).get('login')=='github-actions[bot]' and i.get('body','').startswith(MARKER) and 'pull_request' not in i]
    if len(matches)>1:raise ValueError('Ambiguous acceptance issue')
    body=render(report)
    if len(body.encode())>60000:raise ValueError('Report too large')
    if matches:
        number=matches[0]['number']
        if type(number) is not int:raise ValueError('Invalid issue number')
        return api.call('issues/'+str(number),{'body':body},method='PATCH')
    return api.call('issues',{'title':TITLE,'body':body})

def main():
    if os.environ.get('GITHUB_REPOSITORY')!=REPO or os.environ.get('GITHUB_REF')!='refs/heads/main':
        raise ValueError('Untrusted execution context')
    api=API(os.environ['GH_TOKEN'])
    try:report=collect(api)
    except Exception as exc:
        from datetime import datetime,timezone
        report={'acceptance':'COLLECTION_FAILED','error_type':type(exc).__name__,
                'observed_at':datetime.now(timezone.utc).isoformat(),'collector_commit':os.environ.get('GITHUB_SHA')}
    result=publish(api,report)
    print(json.dumps({'issue_number':result['number'],'acceptance':report['acceptance']}))
    return 0 if report['acceptance']!='COLLECTION_FAILED' else 1

if __name__=='__main__':raise SystemExit(main())
