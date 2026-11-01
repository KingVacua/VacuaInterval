"""BOOK-VACUA FREE_STRICT 1.1: deterministic preparation; no inference or writes to masters."""
import argparse
import copy
import csv
import hashlib
import json
from pathlib import Path
import sys
from datetime import datetime, timezone

VERSION = '1.1.0'
FIELDS = ('stage_id', 'outfit', 'possessions', 'knowledge')

def freeze(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)

def stamp(x):
    if not isinstance(x,str): raise ValueError('timestamp must be string')
    t=datetime.fromisoformat(x.replace('Z','+00:00'))
    if t.tzinfo is None or t.utcoffset() is None: raise ValueError('timezone required')
    return t.astimezone(timezone.utc)

def strings(x):
    return isinstance(x,list) and all(isinstance(v,str) and bool(v) for v in x)

def payload(s):
    return {'stage_id':s['stage_id'],'outfit':sorted(s['outfit'],key=lambda x:x['item_id']),
            'possessions':sorted(s['possessions']),'knowledge':sorted(s['knowledge'])}

def validate(data):
    if not isinstance(data,dict) or data.get('schema')!='VACUA-MASTER/1.0':
        raise ValueError('expected VACUA-MASTER/1.0 object')
    m={}
    for group in ('characters','stages','items','states','events','scenes'):
        rows=data.get(group)
        if not isinstance(rows,list): raise ValueError(group+': list required')
        m[group]={}
        for r in rows:
            if not isinstance(r,dict): raise ValueError(group+': object required')
            rid=r.get('id')
            if not isinstance(rid,str) or not rid or rid in m[group]: raise ValueError(group+': invalid/duplicate id')
            if r.get('status')!='SELECTED' or not isinstance(r.get('source'),str) or not r['source']:
                raise ValueError(rid+': SELECTED working status and source required')
            m[group][rid]=r
    def ref(value,group):
        if not isinstance(value,str) or value not in m[group]: raise ValueError('unknown '+group+' reference')
    def interval(r):
        if stamp(r.get('start'))>=stamp(r.get('end')): raise ValueError(r['id']+': invalid interval')
    for c in m['characters'].values():
        if not all(isinstance(c.get(k),str) and c[k] for k in ('name','voice')) or not isinstance(c.get('identity'),dict) or not c['identity']:
            raise ValueError(c['id']+': name, voice, identity required')
    for a in m['stages'].values():
        ref(a.get('character_id'),'characters')
        if not isinstance(a.get('appearance'),dict): raise ValueError('appearance object required')
        if 'start' in a or 'end' in a: interval(a)
    for item in m['items'].values():
        if not isinstance(item.get('description'),str) or not item['description'] or not strings(item.get('condition_fields')) or not item['condition_fields']:
            raise ValueError('item description and condition_fields required')
        if len(set(item['condition_fields']))!=len(item['condition_fields']): raise ValueError('duplicate condition fields')
        vocab=item.get('condition_values',{})
        if not isinstance(vocab,dict) or any(not strings(v) or not v for v in vocab.values()): raise ValueError('invalid condition vocabulary')
    for s in m['states'].values():
        interval(s);ref(s.get('character_id'),'characters');ref(s.get('stage_id'),'stages')
        stage=m['stages'][s['stage_id']]
        if stage['character_id']!=s['character_id']: raise ValueError('stage owner mismatch')
        if 'start' in stage and not (stamp(stage['start'])<=stamp(s['start']) and stamp(stage['end'])>=stamp(s['end'])):
            raise ValueError('state outside appearance stage interval')
        for field in ('possessions','knowledge'):
            if not strings(s.get(field)) or len(set(s[field]))!=len(s[field]): raise ValueError('invalid/duplicate '+field)
        if not isinstance(s.get('outfit'),list): raise ValueError('outfit list required')
        held=list(s['possessions'])
        for iid in held: ref(iid,'items')
        for w in s['outfit']:
            if not isinstance(w,dict): raise ValueError('invalid garment')
            ref(w.get('item_id'),'items');held.append(w['item_id'])
            cond=w.get('condition');item=m['items'][w['item_id']]
            if not isinstance(cond,dict): raise ValueError('condition object required')
            for key in item['condition_fields']:
                if not isinstance(cond.get(key),str) or not cond[key]: raise ValueError('missing condition '+key)
            for key,allowed in item.get('condition_values',{}).items():
                if key in cond and cond[key] not in allowed: raise ValueError('unrecognized condition value')
        if len(set(held))!=len(held): raise ValueError('duplicate physical item')
    for e in m['events'].values():
        stamp(e.get('time'));ref(e.get('before_state'),'states');ref(e.get('after_state'),'states')
        if not isinstance(e.get('cause'),str) or not e['cause'] or not isinstance(e.get('changes'),dict) or not e['changes']:
            raise ValueError('event cause and changes required')
    for s in m['scenes'].values():
        interval(s)
        if not strings(s.get('cast')) or not s['cast'] or len(set(s['cast']))!=len(s['cast']): raise ValueError('nonempty distinct cast required')
        for cid in s['cast']:ref(cid,'characters')
        if not all(isinstance(s.get(k),str) and s[k] for k in ('location','beat')) or not isinstance(s.get('environment'),dict) or not strings(s.get('reader_withheld')):
            raise ValueError('scene location, beat, environment and withheld list required')
        reqs=s.get('wardrobe_requirements',[])
        if not isinstance(reqs,list):raise ValueError('requirements list required')
        for r in reqs:
            if not isinstance(r,dict) or not isinstance(r.get('character_id'),str) or r['character_id'] not in s['cast'] or not isinstance(r.get('condition'),dict):
                raise ValueError('invalid wardrobe requirement')
            ref(r.get('item_id'),'items')
    return m

def overlaps(a,b):
    return max(stamp(a['start']),stamp(b['start']))<min(stamp(a['end']),stamp(b['end']))

def resolve(m,scene,cid):
    states=[s for s in m['states'].values() if s['character_id']==cid and overlaps(s,scene)]
    if len(states)==1 and stamp(states[0]['start'])<=stamp(scene['start']) and stamp(states[0]['end'])>=stamp(scene['end']):return states[0]
    return None

def inspect(data):
    try:m=validate(data)
    except (ValueError,TypeError,KeyError,OverflowError) as e:
        return None,{'status':'BLOCKED','errors':[{'type':'SCHEMA','detail':str(e)}],'warnings':[]}
    errors=[];warnings=[]
    def flag(kind,ids):errors.append({'type':kind,'records':ids})
    states=list(m['states'].values());scenes=list(m['scenes'].values())
    for i,a in enumerate(states):
        for b in states[i+1:]:
            if not overlaps(a,b):continue
            if a['character_id']==b['character_id']:flag('STATE_OVERLAP',[a['id'],b['id']])
            elif ({w['item_id'] for w in a['outfit']}|set(a['possessions'])) & ({w['item_id'] for w in b['outfit']}|set(b['possessions'])):
                flag('ITEM_CUSTODY_CONFLICT',[a['id'],b['id']])
    for e in m['events'].values():
        a=m['states'][e['before_state']];b=m['states'][e['after_state']]
        if a['character_id']!=b['character_id']:flag('EVENT_CHARACTER',[e['id']])
        if stamp(a['end'])!=stamp(e['time']) or stamp(b['start'])!=stamp(e['time']):flag('EVENT_BOUNDARY',[e['id']])
        expected={k:{'before':payload(a)[k],'after':payload(b)[k]} for k in FIELDS if payload(a)[k]!=payload(b)[k]}
        supplied=copy.deepcopy(e['changes'])
        for delta in supplied.values():
            if not isinstance(delta,dict) or set(delta)!={'before','after'}:flag('EVENT_DELTA',[e['id']]);break
        else:
            for k in ('knowledge','possessions'):
                if k in supplied:
                    for side in ('before','after'):
                        if strings(supplied[k][side]):supplied[k][side]=sorted(supplied[k][side])
            if 'outfit' in supplied:
                for side in ('before','after'):
                    v=supplied['outfit'][side]
                    if isinstance(v,list) and all(isinstance(w,dict) and isinstance(w.get('item_id'),str) for w in v):
                        supplied['outfit'][side]=sorted(v,key=lambda w:w['item_id'])
            if supplied!=expected:flag('EVENT_DELTA',[e['id']])
    for cid in m['characters']:
        ordered=sorted((s for s in states if s['character_id']==cid),key=lambda s:stamp(s['start']))
        for a,b in zip(ordered,ordered[1:]):
            if stamp(a['end'])>stamp(b['start']):continue
            if stamp(a['end'])<stamp(b['start']):warnings.append({'type':'OFFSCREEN_INTERVAL_REVIEW','records':[a['id'],b['id']]})
            if payload(a)!=payload(b):
                n=sum(e['before_state']==a['id'] and e['after_state']==b['id'] for e in m['events'].values())
                if n!=1:flag('UNSUPPORTED_TRANSITION',[a['id'],b['id']])
    for i,s in enumerate(scenes):
        for b in scenes[i+1:]:
            if overlaps(s,b) and set(s['cast'])&set(b['cast']) and s['location']!=b['location']:flag('LOCATION_CONFLICT',[s['id'],b['id']])
        found={cid:resolve(m,s,cid) for cid in s['cast']}
        for cid,state in found.items():
            if state is None:flag('UNRESOLVED_SCENE_STATE',[s['id'],cid])
        for r in s.get('wardrobe_requirements',[]):
            state=found[r['character_id']]
            if state is None:continue
            w=next((w for w in state['outfit'] if w['item_id']==r['item_id']),None)
            if w is None or any(w['condition'].get(k)!=v for k,v in r['condition'].items()):flag('SCENE_WARDROBE_MISMATCH',[s['id'],state['id']])
    return m,{'status':'BLOCKED' if errors else 'READY_FOR_PREPARATION','errors':errors,'warnings':warnings}

def prepare(data,revision):
    if not isinstance(revision,str) or not revision.strip():raise ValueError('source revision required')
    m,report=inspect(data)
    report.update({'version':VERSION,'profile':'FREE_STRICT','source_revision':revision,
        'input_sha256':hashlib.sha256(freeze(data).encode()).hexdigest(),'provider_calls':0})
    packets=[]
    if report['status']!='BLOCKED':
        for scene in m['scenes'].values():
            cast=[]
            for cid in scene['cast']:
                state=resolve(m,scene,cid);c=m['characters'][cid]
                cast.append({'id':cid,'name':c['name'],'identity':c['identity'],'voice':c['voice'],
                    'state_id':state['id'],'stage_id':state['stage_id'],'appearance':m['stages'][state['stage_id']]['appearance'],
                    **{k:payload(state)[k] for k in ('outfit','possessions','knowledge')},
                    'item_descriptions':{i:m['items'][i]['description'] for i in [w['item_id'] for w in state['outfit']]+state['possessions']},
                    'source':state['source']})
            packet={'scene_id':scene['id'],'source_revision':revision,'source':scene['source'],
                'start':scene['start'],'end':scene['end'],'location':scene['location'],'beat':scene['beat'],
                'environment':scene['environment'],'reader_withheld':scene['reader_withheld'],'cast':cast,
                'writing_instruction':'Draft only in an active authorized session. Preserve supplied facts. Separate proposed additions. Do not reveal withheld information. Output remains OPEN.'}
            packet['packet_id']=hashlib.sha256(freeze(packet).encode()).hexdigest()
            packets.append(packet)
    return report,packets

def enforce_free():
    # Process-level defense in depth, not a sandbox for hostile Python code.
    def audit(event,args):
        if event.startswith('socket.') or event in ('subprocess.Popen','os.system','os.exec','os.posix_spawn'):
            raise PermissionError('FREE_STRICT rejects network/process execution')
    sys.addaudithook(audit)

def main():
    p=argparse.ArgumentParser();p.add_argument('command',choices=['check','prepare'])
    p.add_argument('--input',required=True);p.add_argument('--out',required=True);p.add_argument('--source-revision',required=True)
    p.add_argument('--profile',choices=['FREE_STRICT'],default='FREE_STRICT');a=p.parse_args()
    enforce_free()
    try:
        src=Path(a.input)
        if src.stat().st_size>2_000_000:raise ValueError('input exceeds 2 MB')
        def bad(x):raise ValueError('nonfinite JSON constant')
        data=json.loads(src.read_text(encoding='utf-8'),parse_constant=bad)
        report,packets=prepare(data,a.source_revision)
        out=Path(a.out);out.mkdir(parents=True,exist_ok=False)
        (out/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        if report['status']=='BLOCKED':return 2
        if a.command=='prepare':
            content=json.dumps(packets,indent=2)
            if len(content.encode())>1_000_000:raise ValueError('packet exceeds 1 MB')
            (out/'packets.json').write_text(content,encoding='utf-8')
            with (out/'wardrobe.csv').open('x',newline='',encoding='utf-8') as f:
                w=csv.writer(f);w.writerow(['scene','character','state','stage','outfit'])
                for packet in packets:
                    for c in packet['cast']:w.writerow([packet['scene_id'],c['id'],c['state_id'],c['stage_id'],freeze(c['outfit'])])
        print(report['status']);return 0
    except (ValueError,TypeError,KeyError,OSError,OverflowError,RecursionError) as e:
        print('Preparation failed: '+type(e).__name__,file=sys.stderr);return 1

if __name__=='__main__':raise SystemExit(main())
