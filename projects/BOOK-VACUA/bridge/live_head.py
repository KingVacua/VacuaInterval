"""Read-only live HEAD check against GitHub main. Fails closed, never raises, never returns the token."""
import json,os,re,urllib.error,urllib.request
REPO_RE=re.compile(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+')
SHA_RE=re.compile(r'[0-9a-f]{40}')
BRANCH='main'
TIMEOUT=5
MAX_BODY=65536
def check(snapshot_commit,repository,opener=urllib.request.urlopen):
    """Compare the deployed snapshot commit with the live head of main; report UNVERIFIED if the check cannot complete."""
    result={'repository':repository,'branch':BRANCH,'snapshot_commit':snapshot_commit,'live_head':None,'live_head_verified':False,'status':'UNVERIFIED','reason':None,'canonical_authority':'UNCHANGED'}
    token=os.environ.get('GITHUB_READ_TOKEN','')
    if not token:
        result['reason']='NO_TOKEN';return result
    if not isinstance(repository,str) or not REPO_RE.fullmatch(repository):
        result['reason']='INVALID_REPOSITORY';return result
    request=urllib.request.Request('https://api.github.com/repos/'+repository+'/commits/'+BRANCH,headers={'Accept':'application/vnd.github+json','User-Agent':'book-vacua-bridge','X-GitHub-Api-Version':'2022-11-28'})
    request.add_unredirected_header('Authorization','Bearer '+token)
    try:
        with opener(request,timeout=TIMEOUT) as response:
            body=response.read(MAX_BODY)
        sha=str(json.loads(body).get('sha',''))
    except urllib.error.HTTPError as exc:
        result['reason']='HTTP_'+str(exc.code);return result
    except Exception:
        result['reason']='REQUEST_FAILED';return result
    if not SHA_RE.fullmatch(sha):
        result['reason']='UNEXPECTED_RESPONSE';return result
    result['live_head']=sha
    result['live_head_verified']=True
    result['status']='CURRENT' if sha==snapshot_commit else 'DIFFERS'
    return result
