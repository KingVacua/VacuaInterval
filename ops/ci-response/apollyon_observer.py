"""Bounded metadata observer. No GitHub writes or external messages."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess

PREFIX='repos/KingVacua/VacuaInterval'
PATHS={
    'open_prs': PREFIX+'/pulls?state=open&per_page=100',
    'main_runs': PREFIX+'/actions/runs?branch=main&per_page=100',
    'pr19': PREFIX+'/pulls/19',
}

def get(path):
    result=subprocess.run(['gh','api','--hostname','github.com','--method','GET',path],capture_output=True,text=True,timeout=20)
    if result.returncode:raise RuntimeError('GitHub GET unavailable; inspect run diagnostics without revealing credentials')
    return json.loads(result.stdout)

def collect(reader=get):
    report={'schema':1,'observed_at':datetime.now(timezone.utc).isoformat(),'repository':'KingVacua/VacuaInterval','mode':'METADATA_OBSERVER','queries':[],'unknowns':[],'writes_performed':False,'release_approved':False,'pagination':'First 100 records only; full list is NOT asserted','scheduled_execution_certified':False}
    def fetch(name,path):
        report['queries'].append({'method':'GET','path':path})
        try:return reader(path)
        except (RuntimeError,subprocess.TimeoutExpired,ValueError,OSError,KeyError,TypeError):
            report['unknowns'].append(name+': unavailable');return None
    prs=fetch('open_prs',PATHS['open_prs'])
    report['open_prs']=None if prs is None else [{'number':p['number'],'draft':p.get('draft'),'head_sha':p['head']['sha'],'base':p['base']['ref'],'updated_at':p.get('updated_at')} for p in prs]
    runs=fetch('main_runs',PATHS['main_runs'])
    report['main_runs']=None if runs is None else [{'id':r['id'],'name':r['name'],'event':r['event'],'status':r['status'],'conclusion':r.get('conclusion'),'head_sha':r['head_sha'],'created_at':r.get('created_at'),'updated_at':r.get('updated_at')} for r in runs.get('workflow_runs',[])]
    pr=fetch('pr19',PATHS['pr19'])
    if pr:
        sha=pr['head']['sha']
        checks=fetch('pr19_checks',PREFIX+'/commits/'+sha+'/check-runs?per_page=100')
        reviews=fetch('pr19_reviews',PREFIX+'/pulls/19/reviews?per_page=100')
        again=fetch('pr19_consistency',PATHS['pr19'])
        if again is None or again['head']['sha']!=sha:
            report['unknowns'].append('PR19 head stability not established; checks/reviews discarded')
            checks=reviews=None
        report['pr19']={'state':pr['state'],'draft':pr['draft'],'merged':pr.get('merged',False),'head_sha':sha,'check_runs':None if checks is None else [{'id':c['id'],'name':c['name'],'status':c['status'],'conclusion':c.get('conclusion')} for c in checks.get('check_runs',[])],'reviews':None if reviews is None else [{'id':r['id'],'state':r['state'],'commit_id':r.get('commit_id'),'submitted_at':r.get('submitted_at')} for r in reviews]}
    report['fetch_state']='UNKNOWN' if report['unknowns'] else 'OBSERVED'
    return report

def summary(report):
    lines=['# Apollyon observer','# Proposed value: offline repository observations without privileged repair authority.','', 'Observed UTC: '+report['observed_at'],'Fetch state: '+report['fetch_state'],'','## Coverage','GitHub.com only; first 100 open PRs/runs/checks/reviews, not a complete historical audit.','No GHES access, secrets, deploys, merges, issue creation or notifications.','No release approval is inferred. This is a deterministic worker, not the chat assistant running continuously.','', '## Observations']
    if report.get('open_prs') is not None:lines.append('Open PRs observed: '+str(len(report['open_prs'])))
    failures=[r for r in report.get('main_runs') or [] if r['conclusion'] in ['failure','timed_out','action_required']]
    lines.append('Failure-like main runs in fetched sample: '+str(len(failures)))
    lines+=['- Run '+str(r['id'])+': '+r['conclusion'] for r in failures]
    pr=report.get('pr19')
    if pr:
        lines+=['PR19 draft: '+str(pr['draft']), 'PR19 SHA: '+pr['head_sha']]
        if pr['check_runs'] is not None:
            lines.append('PR19 observed checks: '+str(len(pr['check_runs'])))
            lines+=['- Check '+str(c['id'])+': '+c['status']+' / '+str(c['conclusion']) for c in pr['check_runs']]
    lines+=['','## Unknowns']+(['- '+x for x in report['unknowns']] or ['None reported; this does not certify all policies.'])
    return '\n'.join(lines)+'\n'

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',default='apollyon-output');args=parser.parse_args()
    folder=Path(args.output);folder.mkdir(parents=True,exist_ok=True)
    try:report=collect()
    except (ValueError,KeyError,TypeError):
        report={'observed_at':datetime.now(timezone.utc).isoformat(),'fetch_state':'UNKNOWN','unknowns':['Malformed or incompatible API payload'],'writes_performed':False}
    (folder/'observation.json').write_text(json.dumps(report,indent=2)+'\n')
    (folder/'summary.md').write_text(summary(report))
    if report['fetch_state']=='UNKNOWN':raise SystemExit(2)

if __name__=='__main__':main()
