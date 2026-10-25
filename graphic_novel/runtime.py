"""Runtime boundaries. Verification is implemented; persistence remains separate."""
from graphic_novel.intake_auth import verify_input

class MissingCapability(RuntimeError):
    pass

def require(capability):
    raise MissingCapability(f'{capability}: not implemented; consult graphic_novel/gaps.json')

def accept_input(raw=None, headers=None, *, keys=None, guard=None, **options):
    if keys is None or guard is None:
        require('INTAKE_AUTH: trusted keys and persistent guard required')
    return verify_input(raw,headers,keys,guard,**options)

def run_worker(*args, **kwargs):
    require('WORKER_LIFECYCLE')

def run_engines(*args, **kwargs):
    require('ENGINE_ADAPTERS')

def commit_authorized_change(*args, **kwargs):
    require('APPROVAL_COMMIT')
