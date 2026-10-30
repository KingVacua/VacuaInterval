"""Create a bridge bearer key outside Git; print its verification hash only."""
import hashlib,os,secrets,subprocess,sys
from pathlib import Path
def create(path):
    path=Path(path).expanduser().absolute()
    if any(p.is_symlink() for p in [path,*path.parents]):raise ValueError('Symlink key destination denied')
    result=subprocess.run(['git','rev-parse','--show-toplevel'],capture_output=True,text=True)
    if result.returncode==0 and path.is_relative_to(Path(result.stdout.strip()).resolve()):raise ValueError('Key must be stored outside the repository')
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    key=secrets.token_urlsafe(32)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w') as f:f.write(key+'\n')
    return hashlib.sha256(key.encode()).hexdigest()
if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('Usage: keygen.py /absolute/private/path/bridge.key')
    print(create(sys.argv[1]))
