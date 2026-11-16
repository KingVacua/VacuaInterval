"""Single-writer trusted-main poller. Durable intents hold ambiguous delivery."""
from datetime import datetime, timedelta, timezone
import os
import report

WATCHED={'.github/workflows/'+n for n in report.WATCHED}
BOT=report.BOT

def eligible(run, repo, cutoff):
    try:
        return (run.get('path','').split('@')[0] in WATCHED
                and run.get('status')=='completed' and run.get('conclusion') in {'failure','timed_out'}
                and run.get('head_branch')=='main' and run.get('event') in {'push','workflow_dispatch','schedule'}
                and run.get('head_repository',{}).get('full_name')==repo
                and datetime.fromisoformat(run['updated_at'].replace('Z','+00:00'))>=cutoff)
    except (KeyError,ValueError,TypeError,AttributeError):
        return False

# Legacy marker readers retained for compatibility, not used to authorize delivery.
def delivery_marker(run):
    return f'<!-- ci-poll-delivered:{int(run["id"])}:{int(run["run_attempt"])} -->'

def delivered(comments,marker):
    return any(c.get('user',{}).get('login')==BOT and c.get('body')==marker for c in comments)

def main():
    report.policy()  # Disabled/missing/ambiguous target must fail before any API or output.
    cutoff=datetime.now(timezone.utc)-timedelta(hours=24)
    query=cutoff.strftime('%Y-%m-%dT%H:%M:%SZ')
    installed={w['path'] for w in report.pages(report.PREFIX+'actions/workflows','workflows')}
    candidates={}
    for path in sorted(WATCHED & installed):
        filename=path.rsplit('/',1)[-1]
        runs=report.pages(f'{report.PREFIX}actions/workflows/{filename}/runs?branch=main&status=completed&created=%3E%3D{query}','workflow_runs')
        for run in runs:
            if eligible(run,report.REPO,cutoff):
                candidates[(int(run['id']),int(run['run_attempt']))]=run
    verified=0
    for key in sorted(candidates):
        # Hold the batch on unknown; do not silently continue to other destinations.
        report.process(candidates[key])
        verified+=1
    report.evidence('poll-summary.json',{'candidate_count':len(candidates),'verified':verified,'lookback_hours':24})

if __name__=='__main__':
    main()
