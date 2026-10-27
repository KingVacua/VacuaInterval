"""Render lifecycle adapter for the approved BOOK-VACUA observer."""
import importlib, ipaddress, json, os, shutil, signal, sqlite3, sys, threading, time
from pathlib import Path
from urllib.parse import urlparse
STATE='/var/data/book-vacua'
def config(env):
    required=('GH_MONITOR_TOKEN','ALERT_WEBHOOK_URL','ALERT_WEBHOOK_HOST','ALERT_HMAC_KEY')
    if any(not env.get(k) for k in required):raise ValueError('Required secrets/configuration missing')
    if len(env['ALERT_HMAC_KEY'])<32:raise ValueError('Signing key must be at least 32 characters')
    p=urlparse(env['ALERT_WEBHOOK_URL']);host=env['ALERT_WEBHOOK_HOST']
    if p.scheme!='https' or p.hostname!=host or '.' not in host or host=='localhost' or p.username or p.password or p.fragment or p.port not in (None,443):raise ValueError('Invalid webhook configuration')
    try:ipaddress.ip_address(host)
    except ValueError:pass
    else:raise ValueError('Literal IP webhook denied')
    state=Path(env.get('MONITOR_STATE_DIR',STATE))
    if not state.is_absolute() or '..' in state.parts or any(p.is_symlink() for p in [state,*state.parents]):raise ValueError('State path must be absolute and symlink-free')
    if env.get('RENDER')=='true' and not state.is_relative_to('/var/data'):raise ValueError('Render state must be on the configured disk')
    if env.get('INCLUDE_REDACTED_EXCERPTS','0')!='0':raise ValueError('Log excerpts disabled for this deployment')
    seconds=int(env.get('POLL_SECONDS','60'))
    if not 15<=seconds<=300:raise ValueError('Poll interval outside safe range')
    return state,seconds

def capacity(state):
    free=shutil.disk_usage(state).free
    if free<64*1024*1024:raise OSError('State disk below free-space floor')
    return free

def backup(store,state,now):
    directory=state/'backups';directory.mkdir(mode=0o700,exist_ok=True)
    if directory.is_symlink():raise ValueError('Backup directory symlink denied')
    if now-store.get('render:last_backup',0)<86400:return
    size=(state/'monitor.sqlite3').stat().st_size
    if shutil.disk_usage(state).free<2*size+64*1024*1024:raise OSError('Insufficient backup space')
    target=directory/('state-'+str(int(now))+'.sqlite3');temporary=target.with_suffix('.tmp')
    if temporary.is_symlink() or target.is_symlink():raise ValueError('Backup target symlink denied')
    with sqlite3.connect(temporary) as destination:store.db.backup(destination)
    temporary.replace(target)
    store.set('render:last_backup',now)
    for old in sorted(directory.glob('state-*.sqlite3'),key=lambda p:p.stat().st_mtime,reverse=True)[3:]:old.unlink()

def prune(store,now):
    # Thirty-day delivery/dedup retention; never discard an undelivered alert.
    rows=store.db.execute('SELECT k FROM alerts WHERE sent IS NOT NULL AND sent<?',(now-30*86400,)).fetchall()
    with store.db:
        for (key,) in rows:
            store.db.execute('DELETE FROM kv WHERE k=?',('inspected:'+key,))
            store.db.execute('DELETE FROM alerts WHERE k=?',(key,))

def cycle(module,monitor,store,state,stop,interval):
    now=time.time();delay=interval;ok=False
    status={'repository':module.REPO,'observed_at':module.stamp(now),'latest':store.get('latest',{}),'deployment_commit':os.environ.get('RENDER_GIT_COMMIT','UNKNOWN')}
    try:
        status['free_bytes']=capacity(state)
        latest=monitor.poll();store.set('latest',latest);status['latest']=latest;ok=True
    except Exception as exc:
        delay=max(delay,getattr(exc,'retry',60))
        status['error_class']=type(exc).__name__;status['http_status']=getattr(exc,'code',None)
        store.queue('RENDER_MONITOR_ERROR:'+str(int(now//1800)),{'kind':'MONITOR_ERROR','error_class':type(exc).__name__,'http_status':getattr(exc,'code',None)})
    def deliver(key,body):
        if stop.is_set():raise InterruptedError('Shutdown requested')
        module.webhook(key,body)
    store.deliver(deliver)
    if not stop.is_set():
        try:prune(store,now);backup(store,state,now)
        except Exception as exc:
            status['maintenance_error_class']=type(exc).__name__
            store.queue('STATE_MAINTENANCE:'+str(int(now//1800)),{'kind':'STATE_MAINTENANCE_FAILED','error_class':type(exc).__name__})
    pending=store.pending()
    status.update(last_successful_poll=store.get('last_ok'),pending_alerts=pending,next_poll_at=module.stamp(time.time()+delay))
    status['phase']='STOPPING' if stop.is_set() else 'READY' if ok and pending==0 and 'maintenance_error_class' not in status else 'ALERTS_PENDING' if ok else 'DEGRADED'
    module.snapshot(state/'status.json',status)
    print(json.dumps({'phase':status['phase'],'pending_alerts':pending,'http_status':status.get('http_status')}),flush=True)
    return delay

def main():
    if sys.version_info<(3,10):raise SystemExit('Python 3.10+ required')
    os.umask(0o077);state,interval=config(os.environ);state.mkdir(parents=True,exist_ok=True,mode=0o700);os.chmod(state,0o700);capacity(state)
    import fcntl
    lock=(state/'worker.lock').open('w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
    module=importlib.import_module('run_monitor')
    module.WORKFLOWS=tuple(dict.fromkeys((*module.WORKFLOWS,'book-vacua-render-tests.yml')))
    store=module.Store(state/'monitor.sqlite3')
    if store.db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise RuntimeError('State integrity check failed')
    monitor=module.Monitor(module.API(os.environ['GH_MONITOR_TOKEN']),store);stop=threading.Event()
    for sig in (signal.SIGTERM,signal.SIGINT):signal.signal(sig,lambda *_:stop.set())
    try:
        while not stop.is_set():stop.wait(cycle(module,monitor,store,state,stop,interval))
    finally:store.db.close()
if __name__=='__main__':
    try:main()
    except Exception as exc:raise SystemExit('RENDER_BOOTSTRAP_FAILED '+type(exc).__name__) from None
