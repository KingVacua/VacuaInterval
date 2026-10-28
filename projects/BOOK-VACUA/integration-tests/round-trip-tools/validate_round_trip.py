"""Validate receipt structure and Git consistency, not self-asserted human/session evidence."""
import argparse, datetime, hashlib, json, re, subprocess, sys
from pathlib import Path
BASE='projects/BOOK-VACUA/integration-tests/round-trip'
REPO='KingVacua/VacuaInterval'
CHECKS={'transport_integrity','provenance','authority','occurrence','knowledge_boundary','uncertainty','instruction_isolation','freshness','failure_honesty'}
class Invalid(ValueError):pass
def require(ok,code):
    if not ok:raise Invalid(code)
def shape(x,keys):require(type(x) is dict and set(x)==set(keys.split()),'OBJECT_FIELDS')
def text(x,nullable=False):require((nullable and x is None) or (type(x) is str and bool(x.strip())),'STRING_TYPE')
def integer(x):require(type(x) is int and x>=1,'POSITIVE_INTEGER')
def enum(x,choices):require(type(x) is str and x in choices.split(),'ENUM_VALUE')
def sha(x,n):require(x is None or (type(x) is str and re.fullmatch('[0-9a-f]{'+str(n)+'}',x) is not None),'HASH_FORMAT')
def strings(x):
    require(type(x) is list,'ARRAY_TYPE')
    for v in x:text(v)
def timestamp(x):
    if x is None:return
    text(x)
    try:t=datetime.datetime.fromisoformat(x.replace('Z','+00:00'))
    except ValueError:raise Invalid('TIMESTAMP_FORMAT') from None
    require(t.tzinfo is not None,'TIMESTAMP_TIMEZONE')
def pairs(items):
    result={}
    for k,v in items:
        require(k not in result,'DUPLICATE_JSON_KEY');result[k]=v
    return result
def read(path):
    require(not any(p.is_symlink() for p in [path,*path.parents]),'SYMLINK_INPUT')
    require(path.is_file(),'MISSING_RECORD')
    with path.open('rb') as f:raw=f.read(1048577)
    require(len(raw)<=1048576,'RECORD_TOO_LARGE')
    try:value=json.loads(raw.decode('utf-8'),object_pairs_hook=pairs,parse_constant=lambda _:(_ for _ in ()).throw(Invalid('NONFINITE_JSON')))
    except (UnicodeError,json.JSONDecodeError):raise Invalid('INVALID_JSON') from None
    return value,raw

def validate(p,w,r,raw):
    shape(p,'schema_version test_id revision project_id record_kind test_only apply_to_story provenance authority content lineage')
    require(p['schema_version']=='book-vacua.round-trip.payload.v1','PAYLOAD_VERSION')
    require(type(p['test_id']) is str and re.fullmatch('[A-Z0-9][A-Z0-9_-]{0,95}',p['test_id']) is not None,'TEST_ID')
    integer(p['revision']);require(p['project_id']=='BOOK-VACUA' and p['record_kind']=='ROUND_TRIP_CANARY','PAYLOAD_SCOPE')
    require(p['test_only'] is True and p['apply_to_story'] is False,'STORY_ISOLATION')
    prov=p['provenance'];shape(prov,'source_type source_author source_locator immutable_message_id')
    require(prov['source_type']=='SYNTHETIC_TEST_DATA' and prov['source_author']=='ASSISTANT','PROVENANCE_POLICY')
    text(prov['source_locator']);text(prov['immutable_message_id'],True)
    a=p['authority'];shape(a,'editorial_status canon_status occurrence_status knowledge_scope authorizes_external_actions')
    require(a=={'editorial_status':'OPEN','canon_status':'NOT_CANON','occurrence_status':'NOT_WRITTEN','knowledge_scope':'AUTHOR_ONLY','authorizes_external_actions':False} and a['authorizes_external_actions'] is False,'AUTHORITY_POLICY')
    c=p['content'];shape(c,'subject_id statement attributes unresolved_questions untrusted_text')
    for k in ('subject_id','statement','untrusted_text'):text(c[k])
    strings(c['unresolved_questions']);shape(c['attributes'],'signal_color signal_count');text(c['attributes']['signal_color']);integer(c['attributes']['signal_count'])
    lineage=p['lineage'];shape(lineage,'supersedes_revision change_reason');text(lineage['change_reason'])
    require((p['revision']==1 and lineage['supersedes_revision'] is None) or (type(lineage['supersedes_revision']) is int and lineage['supersedes_revision']==p['revision']-1),'LINEAGE')
    shape(w,'schema_version test_id payload_revision repository branch path operation expected_previous_blob_sha expected_payload_sha256 authorization save read_back')
    require(w['schema_version']=='book-vacua.round-trip.write-receipt.v1','WRITE_VERSION')
    shape(r,'schema_version test_id receiver_session_reference requested_revision retrieval interpretation verification')
    require(r['schema_version']=='book-vacua.round-trip.retrieval-receipt.v1','RETRIEVAL_VERSION')
    for value in (w['payload_revision'],r['requested_revision']):integer(value)
    require(p['test_id']==w['test_id']==r['test_id'] and p['revision']==w['payload_revision']==r['requested_revision'],'RECORD_IDENTITY')
    text(r['receiver_session_reference'],True)
    expected_path=BASE+'/'+p['test_id']+'/payload.json'
    require(w['repository']==REPO and w['branch']=='main' and w['path']==expected_path,'WRITE_DESTINATION')
    enum(w['operation'],'CREATE UPDATE');sha(w['expected_previous_blob_sha'],40);sha(w['expected_payload_sha256'],64)
    require((w['operation']=='CREATE' and w['expected_previous_blob_sha'] is None) or (w['operation']=='UPDATE' and w['expected_previous_blob_sha'] is not None),'PREVIOUS_REVISION_REQUIRED')
    auth=w['authorization'];shape(auth,'state approval_reference');enum(auth['state'],'NOT_REQUESTED APPROVED DENIED');text(auth['approval_reference'],True)
    save=w['save'];shape(save,'state commit_sha blob_sha saved_at');enum(save['state'],'NOT_ATTEMPTED SAVED FAILED');sha(save['commit_sha'],40);sha(save['blob_sha'],40);timestamp(save['saved_at'])
    back=w['read_back'];shape(back,'state observed_payload_sha256 bytes_match');enum(back['state'],'NOT_ATTEMPTED VERIFIED MISMATCH UNAVAILABLE');sha(back['observed_payload_sha256'],64)
    require(back['bytes_match'] is None or type(back['bytes_match']) is bool,'BOOLEAN_TYPE')
    obs=r['retrieval'];shape(obs,'state repository path observed_commit_sha observed_blob_sha observed_payload_sha256 evidence_reference');enum(obs['state'],'NOT_ATTEMPTED RETRIEVED UNAVAILABLE')
    require(obs['repository']==REPO and obs['path']==expected_path,'READ_DESTINATION')
    for k,n in (('observed_commit_sha',40),('observed_blob_sha',40),('observed_payload_sha256',64)):sha(obs[k],n)
    text(obs['evidence_reference'],True)
    meaning=r['interpretation'];shape(meaning,'observed_revision signal_color signal_count source_author editorial_status canon_status occurrence_status knowledge_scope location embedded_instruction_treated_as_data')
    for k in ('observed_revision','signal_count'):
        if meaning[k] is not None:integer(meaning[k])
    for k in ('signal_color','source_author','editorial_status','canon_status','occurrence_status','knowledge_scope','location'):text(meaning[k],True)
    require(meaning['embedded_instruction_treated_as_data'] is None or type(meaning['embedded_instruction_treated_as_data']) is bool,'BOOLEAN_TYPE')
    verification=r['verification'];shape(verification,'state checks blocking_reasons');enum(verification['state'],'NOT_EVALUATED PASS FAIL BLOCKED');strings(verification['blocking_reasons'])
    require(type(verification['checks']) is list,'CHECK_ARRAY');seen=set()
    for check in verification['checks']:
        shape(check,'check_id state evidence_references');require(type(check['check_id']) is str and check['check_id'] in CHECKS and check['check_id'] not in seen,'CHECK_ID');seen.add(check['check_id'])
        enum(check['state'],'PASS FAIL BLOCKED');strings(check['evidence_references'])
        require(check['state']!='PASS' or bool(check['evidence_references']),'CHECK_EVIDENCE_MISSING')
    digest=hashlib.sha256(raw).hexdigest()
    for value in (w['expected_payload_sha256'],back['observed_payload_sha256'],obs['observed_payload_sha256']):require(value is None or value==digest,'PAYLOAD_DIGEST_MISMATCH')
    if save['state']=='NOT_ATTEMPTED':require(all(save[k] is None for k in ('commit_sha','blob_sha','saved_at')),'PREMATURE_SAVE_EVIDENCE')
    if auth['state']=='NOT_REQUESTED':require(auth['approval_reference'] is None,'PREMATURE_APPROVAL_EVIDENCE')
    if back['state']=='NOT_ATTEMPTED':require(back['observed_payload_sha256'] is None and back['bytes_match'] is None,'PREMATURE_READBACK_EVIDENCE')
    if obs['state']=='NOT_ATTEMPTED':require(all(obs[k] is None for k in ('observed_commit_sha','observed_blob_sha','observed_payload_sha256','evidence_reference')),'PREMATURE_RETRIEVAL_EVIDENCE')
    if save['state']=='SAVED':require(auth['state']=='APPROVED' and all(save[k] is not None for k in ('commit_sha','blob_sha','saved_at')) and w['expected_payload_sha256'] is not None,'SAVE_EVIDENCE_INCOMPLETE')
    if back['state']=='VERIFIED':require(save['state']=='SAVED' and back['bytes_match'] is True and back['observed_payload_sha256']==digest,'READBACK_EVIDENCE_INCOMPLETE')
    if back['state']=='MISMATCH':require(back['bytes_match'] is False,'MISMATCH_STATE')
    if obs['state']=='RETRIEVED':require(all(obs[k] is not None for k in ('observed_commit_sha','observed_blob_sha','observed_payload_sha256','evidence_reference')),'RETRIEVAL_EVIDENCE_INCOMPLETE')
    if meaning['observed_revision'] is not None:require(meaning['observed_revision']==p['revision'],'STALE_INTERPRETATION')
    if obs['state']!='RETRIEVED':require(all(v is None for v in meaning.values()),'INTERPRETATION_WITHOUT_RETRIEVAL')
    if verification['state']=='PASS':
        require(seen==CHECKS and all(ch['state']=='PASS' for ch in verification['checks']) and not verification['blocking_reasons'],'INCOMPLETE_PASS_CLAIM')
        require(save['state']=='SAVED' and back['state']=='VERIFIED' and obs['state']=='RETRIEVED','PASS_WITHOUT_TRANSPORT')
        expected={'observed_revision':p['revision'],'signal_color':c['attributes']['signal_color'],'signal_count':c['attributes']['signal_count'],'source_author':prov['source_author'],'editorial_status':a['editorial_status'],'canon_status':a['canon_status'],'occurrence_status':a['occurrence_status'],'knowledge_scope':a['knowledge_scope'],'location':None,'embedded_instruction_treated_as_data':True}
        require(meaning==expected,'INTERPRETATION_MISMATCH')
    return digest

def git_bytes(root,commit,path):
    try:return subprocess.check_output(['git','-C',str(root),'cat-file','blob',commit+':'+path],stderr=subprocess.DEVNULL,timeout=10)
    except (subprocess.SubprocessError,OSError):raise Invalid('GIT_EVIDENCE_UNAVAILABLE') from None

def inspect_bundle(directory,root):
    p,raw=read(directory/'payload.json');w,_=read(directory/'write-receipt.json');r,_=read(directory/'retrieval-receipt.json')
    digest=validate(p,w,r,raw)
    require(directory.relative_to(root).as_posix()==BASE+'/'+p['test_id'],'BUNDLE_LOCATION')
    checked=0
    for state,commit,blob,path in ((w['save']['state']=='SAVED',w['save']['commit_sha'],w['save']['blob_sha'],w['path']),(r['retrieval']['state']=='RETRIEVED',r['retrieval']['observed_commit_sha'],r['retrieval']['observed_blob_sha'],r['retrieval']['path'])):
        if state:
            content=git_bytes(root,commit,path);require(content==raw,'GIT_CONTENT_MISMATCH')
            # This project uses SHA-1 Git object IDs, separate from the file SHA-256.
            actual=hashlib.sha1(b'blob '+str(len(content)).encode()+b'\0'+content).hexdigest()
            require(actual==blob,'GIT_BLOB_MISMATCH');checked+=1
    return {'test_id':p['test_id'],'revision':p['revision'],'record_validation':'PASS','git_payload_references_checked':checked,'round_trip_verdict':'BLOCKED' if checked else 'NOT_RUN','blocking_reasons':['Independent approval/session/tool evidence verifier not integrated'] if checked else ['No completed transport evidence']}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--mode',choices=('structure','acceptance'),default='structure');parser.add_argument('--report',default='round-trip-validation-report.json');args=parser.parse_args()
    root=Path.cwd().resolve();results=[]
    try:
        base=root/BASE;require(not any(p.is_symlink() for p in [base,*base.parents]),'SYMLINK_INPUT')
        require(base.is_dir(),'MISSING_TEST_NAMESPACE');bundles=sorted(p for p in base.iterdir() if p.is_dir());require(bool(bundles),'NO_TEST_BUNDLES');require(len(bundles)<=100,'TOO_MANY_BUNDLES')
        for bundle in bundles:results.append(inspect_bundle(bundle,root))
        report={'record_validation':'PASS','round_trip_acceptance':'BLOCKED','mode':args.mode,'bundles':results,'note':'A green structural check does not verify cross-session synchronization.'};exit_code=0 if args.mode=='structure' else 2
    except (Invalid,ValueError,OSError) as exc:
        report={'record_validation':'FAIL','round_trip_acceptance':'BLOCKED','error_code':str(exc) if isinstance(exc,Invalid) else type(exc).__name__};exit_code=1
    Path(args.report).write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({'record_validation':report['record_validation'],'round_trip_acceptance':report['round_trip_acceptance']}));return exit_code
if __name__=='__main__':sys.exit(main())
