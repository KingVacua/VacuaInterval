"""Privileged responder reads API metadata, never failed-branch artifacts/code."""
import hashlib
import hmac
import json
import os
from pathlib import Path
import subprocess
import time
import urllib.parse
import urllib.request

def api(path, method='GET', body=None):
    args=['gh','api','--method',method,path]
    if body is not None:
        args += ['--input','-']
    p=subprocess.run(args,input=json.dumps(body) if body is not None else None,capture_output=True,text=True)
    if p.returncode:
        raise RuntimeError('GitHub API failed')
    return json.loads(p.stdout) if p.stdout.strip() else None

def pages(path, key=None):
    result=[]
    for page in range(1,1001):
        sep='&' if '?' in path else '?'
        data=api(f'{path}{sep}per_page=100&page={page}')
        batch=data[key] if key else data
        result.extend(batch)
        if len(batch)<100:
            return result
    raise RuntimeError('pagination limit exceeded')

def external(url, body, headers=None):
    if urllib.parse.urlparse(url).scheme != 'https':
        raise ValueError('HTTPS required')
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):
            return None
    req=urllib.request.Request(url,data=body,method='POST',headers={'Content-Type':'application/json',**(headers or {})})
    with urllib.request.build_opener(NoRedirect).open(req,timeout=20) as response:
        return response.read()

def main():
    event=json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text())
    run=event['workflow_run']; repo=os.environ['GH_REPO']; rid=int(run['id'])
    current=api(f'repos/{repo}/actions/runs/{rid}')
    if int(current['run_attempt']) != int(run['run_attempt']):
        return
    if current['conclusion'] != run['conclusion']:
        raise RuntimeError('run conclusion drift')
    if run['conclusion'] not in {'failure','timed_out'}:
        return
    jobs=pages(f'repos/{repo}/actions/runs/{rid}/attempts/{run["run_attempt"]}/jobs','jobs')
    bad=[j for j in jobs if j.get('conclusion') in {'failure','timed_out','action_required','startup_failure','stale'}]
    evidence={'run_id':rid,'attempt':run['run_attempt'],'sha':run['head_sha'],'conclusion':run['conclusion'],'url':run['html_url'],'jobs':[{'id':j['id'],'url':j['html_url'],'conclusion':j.get('conclusion')} for j in bad]}
    out=Path('response-output'); out.mkdir(exist_ok=True)
    (out/'incident.json').write_text(json.dumps(evidence,indent=2)+'\n')
    security=run.get('path','').split('@')[0]=='.github/workflows/project-security-scan.yml'
    marker=f'<!-- ci-response:{rid} -->'
    issues=pages(f'repos/{repo}/issues?state=all')
    issue=next((i for i in issues if 'pull_request' not in i and marker in (i.get('body') or '') and i.get('user',{}).get('login')=='github-actions[bot]'),None)
    category='security scan execution failure; human severity review required' if security else 'CI failure after source retry policy, if configured'
    body=f'{marker}\nRun: {run["html_url"]}\nCommit: `{run["head_sha"]}`\nAttempt: {run["run_attempt"]}\nClassification: {category}\n\nRestricted job/log links:\n'+'\n'.join(j['html_url'] for j in bad)
    errors=[]
    def safe(name,fn):
        try:
            return fn()
        except Exception:
            errors.append(name)
            print(f'::error::{name} failed; secret-bearing exception suppressed')
    def upsert():
        if issue:
            return api(f'repos/{repo}/issues/{issue["number"]}','PATCH',{'body':body,'state':'open'})
        return api(f'repos/{repo}/issues','POST',{'title':f'CI incident: run {rid}','body':body})
    issue=safe('issue upsert',upsert)
    if issue and os.getenv('INCIDENT_ASSIGNEE'):
        safe('assignment',lambda:api(f'repos/{repo}/issues/{issue["number"]}/assignees','POST',{'assignees':[os.environ['INCIDENT_ASSIGNEE']]}))
    if issue and security:
        def label():
            names={x['name'] for x in pages(f'repos/{repo}/labels')}
            if 'security-triage' not in names:
                api(f'repos/{repo}/labels','POST',{'name':'security-triage','color':'B60205'})
            api(f'repos/{repo}/issues/{issue["number"]}/labels','POST',{'labels':['security-triage']})
        safe('security label',label)
    slack=os.getenv('SLACK_BOT_TOKEN'); channel=os.getenv('SLACK_CHANNEL')
    if bool(slack) != bool(channel):
        errors.append('incomplete Slack configuration')
    if slack and channel:
        def notify():
            payload={'channel':channel,'text':f'CI failure: {repo}, run {rid}\n{run["html_url"]}','mrkdwn':False,'unfurl_links':False,'unfurl_media':False}
            result=json.loads(external('https://slack.com/api/chat.postMessage',json.dumps(payload).encode(),{'Authorization':'Bearer '+slack}))
            if not result.get('ok'):
                raise RuntimeError('Slack rejected request')
        safe('Slack',notify)
    hook=os.getenv('WEBHOOK_URL'); secret=os.getenv('WEBHOOK_SECRET')
    if hook:
        def webhook():
            if not secret:
                raise RuntimeError('missing signing secret')
            raw=json.dumps(evidence,sort_keys=True,separators=(',',':')).encode()
            stamp=str(int(time.time()))
            signature=hmac.new(secret.encode(),stamp.encode()+b'.'+raw,hashlib.sha256).hexdigest()
            external(hook,raw,{'X-CI-Timestamp':stamp,'X-CI-Signature':'sha256='+signature,'X-CI-Event-ID':f'{repo}:{rid}:{run["run_attempt"]}'})
        safe('webhook',webhook)
    (out/'delivery.json').write_text(json.dumps({'errors':errors,'slack_configured':bool(slack and channel),'webhook_configured':bool(hook)}))
    if errors:
        raise SystemExit(1)

if __name__=='__main__':
    main()
