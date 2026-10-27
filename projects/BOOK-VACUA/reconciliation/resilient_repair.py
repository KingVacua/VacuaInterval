"""Bounded read retries and uncertain-publication recovery; no new write authority."""
import base64
import json
import os
import random
import ssl
import time
import urllib.error
from pathlib import Path
import approved_repair as core

BaseAPI = core.API
INSTANCES = []

def save_json(path,value):
    path=Path(path);temp=path.with_name(path.name+'.tmp')
    with open(temp,'w',encoding='utf-8') as f:
        json.dump(value,f,indent=2);f.flush();os.fsync(f.fileno())
    os.replace(temp,path)

def transient(exc):
    if isinstance(exc,urllib.error.HTTPError):
        return exc.code in {408,429,500,502,503,504}
    if isinstance(exc,urllib.error.URLError):
        return not isinstance(exc.reason,ssl.SSLCertVerificationError)
    return isinstance(exc,TimeoutError)

class HealingAPI(BaseAPI):
    def __init__(self,token):
        super().__init__(token)
        self.state={'phase':'started','events':[]}
        self.plan=None
        self.plan_hash=None
        event_path=os.environ.get('GITHUB_EVENT_PATH')
        if event_path:
            event=json.loads(Path(event_path).read_text())
            inputs=event['inputs']
            self.plan=core.parse_plan(inputs['repair_plan'],inputs['plan_sha256'])
            self.plan_hash=inputs['plan_sha256']
        INSTANCES.append(self)

    def checkpoint(self,phase,**fields):
        self.state.update(phase=phase,**fields)
        save_json('approved-repair-checkpoint.json',self.state)

    def call(self,path,data=None,method=None):
        verb=method or ('GET' if data is None else 'POST')
        if verb!='GET':
            self.checkpoint('write_intent',operation=path)
            if path=='git/refs/heads/main':
                self.checkpoint('ref_update_attempted',intended_commit=data['sha'])
            result=super().call(path,data,method)
            if path=='git/commits':
                self.checkpoint('commit_created',created_commit=result['sha'],
                                expected_tree=data['tree'],expected_parents=data['parents'])
            if path=='git/refs/heads/main':
                self.checkpoint('ref_update_returned',intended_commit=data['sha'])
            return result
        for attempt in range(3):
            try:
                return super().call(path)
            except (urllib.error.URLError,TimeoutError) as exc:
                retry=transient(exc) and attempt<2
                self.state['events'].append({'operation':path,'attempt':attempt+1,
                                             'error_type':type(exc).__name__,'retry':retry})
                save_json('approved-repair-checkpoint.json',self.state)
                if not retry: raise
                time.sleep(min(4,2**attempt)+random.random())
        raise RuntimeError('Unreachable')

    def recover(self):
        commit=self.state.get('intended_commit')
        if not commit or not self.plan:
            return {'status':'blocked_no_publication_attempt'}
        current=self.call('git/ref/heads/main')['object']['sha']
        if current==self.plan['base_commit']:
            return {'status':'not_applied_at_check','current_main':current}
        if current!=commit:
            comparison=self.call('compare/'+commit+'...'+current)
            if comparison.get('status') not in {'ahead','identical'}:
                return {'status':'conflict_requires_review','current_main':current}
        saved=self.call('git/commits/'+commit)
        if (saved['tree']['sha']!=self.state.get('expected_tree') or
            [p['sha'] for p in saved['parents']]!=[self.plan['base_commit']]):
            raise ValueError('Recovery ancestry/tree mismatch')
        for change in self.plan['changes']:
            record=self.call('contents/'+change['path']+'?ref='+commit)
            if record.get('type')!='file' or record.get('encoding')!='base64':
                raise ValueError('Recovery requires plain file content')
            text=base64.b64decode(record['content']).decode('utf-8')
            if core.text_hash(text)!=change['after_sha256']:
                raise ValueError('Recovery content mismatch')
        self.checkpoint('recovered_verified',verified_commit=commit)
        return {'status':'saved_verified_recovered','commit':commit,'current_main':current,
                'plan_sha256':self.plan_hash,'new_write_performed_by_recovery':False,
                'scope':'Saved commit verified; newer main content is not asserted identical.'}

def main():
    core.API=HealingAPI
    result=core.main()
    if result==0 or not INSTANCES: return result
    api=INSTANCES[-1]
    try:
        recovered=api.recover()
    except Exception as exc:
        recovered={'status':'outcome_unverified','error_type':type(exc).__name__,
                   'action':'Inspect current state; do not blindly repeat or roll back writes.'}
    save_json('approved-repair-report.json',recovered)
    print(json.dumps(recovered))
    return 0 if recovered['status']=='saved_verified_recovered' else 1

if __name__=='__main__': raise SystemExit(main())
