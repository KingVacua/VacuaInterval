"""Explicit fail-closed interfaces. No stub is a working production engine."""
class MissingCapability(RuntimeError):
    pass

def require(capability):
    raise MissingCapability(f'{capability}: not implemented; consult graphic_novel/gaps.json')

def accept_input(*args, **kwargs):
    require('INTAKE_AUTH')

def run_worker(*args, **kwargs):
    require('WORKER_LIFECYCLE')

def run_engines(*args, **kwargs):
    require('ENGINE_ADAPTERS')

def commit_authorized_change(*args, **kwargs):
    require('APPROVAL_COMMIT')
