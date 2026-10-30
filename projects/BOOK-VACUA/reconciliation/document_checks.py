"""BOOK-VACUA read-only checks and explicit repair recommendations; stdlib."""
import argparse
import json
import os
import re
import subprocess
import unittest
from pathlib import Path

BRAIN = 'canon/BRAIN.md'
BIBLE = 'projects/BOOK-VACUA/WORKING-BIBLE.md'
FIELDS = {'project','role','what','where','how','overlap-with','hybrid-element','source-project','vacua-ref','status'}

def finding(code, message, repair, severity='error'):
    return dict(code=code,message=message,repair=repair,severity=severity,automatic_write=False)

def section(text):
    marker = '\n## BOOK-VACUA\n'
    if text.count(marker) != 1:
        raise ValueError('BOOK-VACUA boundary missing or duplicated')
    prefix, rest = text.split(marker)
    end = re.search(r'\n## ',rest)
    if end is None: raise ValueError('Trailing section boundary missing')
    return prefix,rest[:end.start()],rest[end.start():]

METADATA = {'status','facts','patches','conflicts','retired'}

def metadata(text,records):
    front=re.split(r'^### ',text,maxsplit=1,flags=re.M)[0]
    pairs=[];issues=[]
    for line in front.splitlines():
        if not line.strip(): continue
        match=re.fullmatch(r'([a-z-]+):[ \t]*(.*)',line)
        if not match:
            issues.append(finding('INVALID_METADATA','Unparsed section text','Use reviewed metadata fields; preserve unsupported text for migration.'))
        else: pairs.append(match.groups())
    values=dict(pairs)
    if len(pairs)!=len(values) or set(values)!=METADATA or any(not v.strip() for v in values.values()):
        issues.append(finding('INVALID_METADATA','Missing, duplicate, unknown or blank metadata','Review section metadata; do not infer authority.'))
    items=[]
    if values.get('patches')!='none':
        for item in values.get('patches','').split(','):
            match=re.fullmatch(r'(BOOK-VACUA-[0-9]{4,}) \((OPEN|HYBRID|LOCKED|RETIRED)\)',item.strip())
            if match: items.append(match.groups())
            else: issues.append(finding('PATCH_INDEX_MISMATCH','Invalid index item','Derive index entries from actual reviewed records.'))
    expected={ident:record['fields'].get('status') for ident,record in records.items()}
    if len(items)!=len(dict(items)) or dict(items)!=expected:
        issues.append(finding('PATCH_INDEX_MISMATCH','Index does not match records','Keep one correctly statused index entry per record.'))
    return values,issues

def parse(text):
    result = {}; issues = []
    matches = list(re.finditer(r'^### ([^\n]+)\n',text,re.M))
    for index,m in enumerate(matches):
        title=m.group(1); match=re.fullmatch(r'(BOOK-VACUA-[0-9]{4,})(?:\s+.*)?',title)
        if not match:
            issues.append(finding('INVALID_HEADING',title,'Use a unique BOOK-VACUA-NNNN ID; preserve the original as source evidence.'))
            continue
        ident=match.group(1)
        end=matches[index+1].start() if index+1<len(matches) else len(text)
        body=text[m.end():end].strip()
        pairs=re.findall(r'^([a-z-]+):[ \t]*(.*)$',body,re.M)
        fields=dict(pairs)
        if ident in result:
            issues.append(finding('ID_COLLISION',ident,'Preserve existing record; allocate an unused ID to the incoming proposal.'))
        if len(pairs)!=len(fields) or set(fields)!=FIELDS or any(not fields.get(k,'').strip() for k in FIELDS):
            issues.append(finding('INVALID_FIELDS',ident,'Restore required unique nonempty fields from the original source.'))
        if fields.get('project')!='BOOK-VACUA' or fields.get('how') not in {'ADD','DEEPEN','HYBRID','RETIRE-PROPOSAL'} or fields.get('status') not in {'OPEN','HYBRID','LOCKED','RETIRED'}:
            issues.append(finding('INVALID_PATCH',ident,'Review project, operation and status against Brain Law.'))
        if any(line.strip() and not re.fullmatch(r'[a-z-]+:[ \t]*.*',line) for line in body.splitlines()):
            issues.append(finding('UNPARSED_PATCH_TEXT',ident,'Use a reviewed template migration for unsupported record text.'))
        result[ident]=dict(body=body,fields=fields,title=title)
    return result,issues

def inspect(old_brain,new_brain,old_bible,new_bible):
    if any(not isinstance(v,str) or len(v.encode('utf-8'))>2000000 for v in (old_brain,new_brain,old_bible,new_bible)):
        raise ValueError('Invalid or oversized document')
    issues=[]
    a,b,c=section(old_brain); x,y,z=section(new_brain)
    if (a,c)!=(x,z):
        issues.append(finding('SCOPE_CHANGE','Outside BOOK-VACUA changed.','Separate independently authorized project/header changes; do not auto-revert them.'))
    old,old_issues=parse(b); new,new_issues=parse(y)
    old_meta,old_meta_issues=metadata(b,old)
    new_meta,new_meta_issues=metadata(y,new)
    old_issues.extend(old_meta_issues);new_issues.extend(new_meta_issues)
    if any(old_meta.get(k)!=new_meta.get(k) for k in METADATA-{'patches'}):
        issues.append(finding('METADATA_AUTHORITY_CHANGE','Protected section metadata changed','Use a separate explicitly authorized migration; ordinary repair cannot grant canon authority.'))
    if list(new)[:len(old)]!=list(old):
        issues.append(finding('PARENT_ORDER_CHANGED','Parent ordering changed','Keep parents in place and append new proposals.'))
    issues.extend(new_issues)
    for issue in old_issues:
        issues.append(finding('BASE_INVALID',issue['message'],'Repair the baseline through an explicitly reviewed migration.'))
    for ident,record in old.items():
        if ident not in new or record['body']!=new[ident]['body'] or record['title']!=new[ident]['title']:
            issues.append(finding('PARENT_CHANGED',ident,'Preserve parent entry; propose a new DEEPEN/HYBRID record or reviewed correction.'))
    for ident,record in new.items():
        if ident not in old:
            fields=record['fields']
            if fields.get('status') not in {'OPEN','HYBRID'}:
                issues.append(finding('PROMOTION_GATE',ident,'Require separate exact-content approval and an authorized status-change process.'))
            if fields.get('source-project')!='THIS':
                issues.append(finding('CROSS_PROJECT_REVIEW',ident,'Verify explicit source-project authorization; this gate cannot grant access.'))
    if not new_bible.startswith(old_bible):
        issues.append(finding('BIBLE_REWRITE','Bible no longer preserves its exact prefix.','Prepare a three-way, source-preserving migration; do not overwrite newer work.'))
    if old_bible!=new_bible or old_brain!=new_brain:
        issues.append(finding('EDITORIAL_REVIEW','Story records changed.','Check source freshness, meaning, chronology and unresolved alternatives.','notice'))
    return issues

def git(*args):
    return subprocess.check_output(['git',*args],text=True,encoding='utf-8',stderr=subprocess.DEVNULL).strip()

def snapshot(sha,path):
    return subprocess.check_output(['git','show',sha+':'+path],text=True,encoding='utf-8',stderr=subprocess.DEVNULL)

def run(event_name,event):
    head=git('rev-parse','HEAD'); base=None
    if event_name=='pull_request':
        head=event['pull_request']['head']['sha'];base=event['pull_request']['base']['sha']
    elif event_name=='push':
        expected=event.get('after')
        if expected and expected!=head: raise ValueError('Checkout does not match push head')
        base=event.get('before')
    elif event_name in {'workflow_dispatch','schedule','local'}:
        base=head
    else: raise ValueError('Unsupported workflow event')
    if not base or set(base)=={'0'}:
        return dict(status='blocked',findings=[finding('BASELINE_REQUIRED','No valid before revision.','Select and review an explicit baseline; do not invent one.')],head_commit=head)
    if any(not isinstance(v,str) or not re.fullmatch(r'[0-9a-f]{40}',v) for v in (base,head)):
        raise ValueError('Invalid commit identifier')
    actual=git('rev-parse','HEAD')
    if actual!=head: raise ValueError('Checkout does not match evaluated head')
    issues=inspect(snapshot(base,BRAIN),snapshot(head,BRAIN),snapshot(base,BIBLE),snapshot(head,BIBLE))
    return dict(status='blocked' if any(x['severity']=='error' for x in issues) else 'structurally_clear',
                findings=issues,base_commit=base,head_commit=head,
                brain_blob=git('rev-parse',head+':'+BRAIN),bible_blob=git('rev-parse',head+':'+BIBLE),
                comparison='baseline self-audit only' if base==head else 'recorded event base versus head')

class Tests(unittest.TestCase):
    def brain(self,patch=''):
        entries=re.findall(r'^### (BOOK-VACUA-[0-9]{4,})[^\n]*\n(?:(?!^### ).)*?^status: (OPEN|HYBRID|LOCKED|RETIRED)$',patch,re.M|re.S)
        index=', '.join(ident+' ('+status+')' for ident,status in entries) or 'none'
        return '# BRAIN\n\n## BOOK-VACUA\nstatus: SEALED\nfacts: none\npatches: '+index+'\nconflicts: none\nretired: none\n'+patch+'\n## OTHER\nunchanged\n'
    def patch(self):
        values={'project':'BOOK-VACUA','role':'Scribe','what':'Reference','where':BIBLE,'how':'ADD','overlap-with':'none','hybrid-element':'none','source-project':'THIS','vacua-ref':'explicit request','status':'OPEN'}
        return '\n### BOOK-VACUA-0011\n'+''.join(k+': '+v+'\n' for k,v in values.items())
    def errors(self,old,new,a='base',b='base'):
        return [x['code'] for x in inspect(old,new,a,b) if x['severity']=='error']
    def test_append(self): self.assertFalse(self.errors(self.brain(),self.brain(self.patch()),b='base addendum'))
    def test_duplicates(self): self.assertIn('ID_COLLISION',self.errors(self.brain(),self.brain(self.patch()*2)))
    def test_malformed(self): self.assertIn('INVALID_HEADING',self.errors(self.brain(),self.brain('### wrong\n')))
    def test_duplicate_fields(self): self.assertIn('INVALID_FIELDS',self.errors(self.brain(),self.brain(self.patch()+'status: OPEN\n')))
    def test_parent(self): self.assertIn('PARENT_CHANGED',self.errors(self.brain(self.patch()),self.brain(self.patch().replace('Reference','Changed'))))
    def test_scope(self): self.assertIn('SCOPE_CHANGE',self.errors(self.brain(),self.brain().replace('unchanged','changed')))
    def test_promotion(self): self.assertIn('PROMOTION_GATE',self.errors(self.brain(),self.brain(self.patch().replace('status: OPEN','status: LOCKED'))))
    def test_bible(self): self.assertIn('BIBLE_REWRITE',self.errors(self.brain(),self.brain(),b='replacement'))
    def test_unchanged(self): self.assertFalse(self.errors(self.brain(self.patch()),self.brain(self.patch())))

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--self-test',action='store_true')
    parser.add_argument('--event-name',default='local');parser.add_argument('--event-file')
    parser.add_argument('--report',default='reconciliation-report.json');args=parser.parse_args()
    if args.self_test:
        result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
        return 0 if result.wasSuccessful() else 1
    report=dict(status='blocked',findings=[])
    try:
        event=json.loads(Path(args.event_file).read_text(encoding='utf-8')) if args.event_file else {}
        report=run(args.event_name,event)
    except Exception as exc:
        report['findings']=[finding('CHECK_FAILURE',type(exc).__name__,'Inspect checkout, event format and required source files; retry after correction.')]
    report.update(read_only=True,approval_granted=False,
                  limits='Structural checks only. No semantic merge, authenticated approval, remote freshness check, repair write or continuous service.')
    Path(args.report).write_text(json.dumps(report,indent=2),encoding='utf-8')
    summary=os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary,'a') as f: f.write('## BOOK-VACUA reconciliation\n\n```json\n'+json.dumps(report,indent=2)+'\n```\n')
    print(json.dumps({'status':report['status'],'findings':len(report['findings'])}))
    return 0 if report['status']=='structurally_clear' else 1

if __name__=='__main__': raise SystemExit(main())
