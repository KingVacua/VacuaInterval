"""Conservative workflow policy audit; read-only, no network or execution.
HIGH findings block. MEDIUM findings require review. Not full data-flow analysis.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import yaml

class Loader(yaml.SafeLoader):
    pass

def unique(loader,node,deep=False):
    loader.flatten_mapping(node)
    result={}
    for k,v in node.value:
        key=loader.construct_object(k,deep=deep)
        if key in result:
            raise ValueError("duplicate YAML key")
        result[key]=loader.construct_object(v,deep=deep)
    return result
Loader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,unique)
PIN=re.compile(r"[^@\s]+@[0-9a-f]{40}\Z")
RISKY={"pull_request_target","workflow_run","issue_comment","pull_request_review","pull_request_review_comment"}
# A self-hosted runner is allowed only when all three hold: manual-only trigger,
# read-only token, and no step that writes. No file name is allowlisted, so a
# renamed or copied workflow is judged by what it does, not by what it is called.
SELF_HOSTED_WRITE=re.compile(
    r"\bgit\s+(?:push|commit|tag|apply|remote\s+add)\b"
    r"|\bgh\s+pr\s+(?:create|comment|edit|merge)\b"
    r"|\bgh\s+api\b[^\n]*(?:-X|--method)\s*(?:POST|PATCH|PUT|DELETE)\b"
    r"|\bcurl\b[^\n]*(?:-X|--request)\s*(?:POST|PATCH|PUT|DELETE)\b")

def write_step(job):
    """True when a job has a step that writes, or a shape this check cannot read."""
    steps=job.get("steps")
    if not isinstance(steps,list):
        return True
    for step in steps:
        if not isinstance(step,dict):
            return True
        run=step.get("run","")
        if not isinstance(run,str):
            return True
        if SELF_HOSTED_WRITE.search(run):
            return True
    return False

def audit(text,name="fixture"):
    findings=[]
    def add(rule,severity,job,message):
        findings.append(dict(rule=rule,severity=severity,file=name,job=str(job),message=message))
    try:
        doc=yaml.load(text,Loader=Loader)
        if not isinstance(doc,dict):
            raise ValueError("workflow must be a mapping")
        on=doc.get("on",doc.get(True))
        triggers={on} if isinstance(on,str) else set(on or {})
        jobs=doc.get("jobs")
        if not triggers or not isinstance(jobs,dict) or not jobs:
            raise ValueError("missing triggers or jobs")
        risky=bool(triggers & RISKY)
        if risky:
            add("TRIGGER","HIGH","-","Privileged low-trust trigger requires redesign or separately reviewed policy")
        if "permissions" not in doc:
            add("PERMISSIONS","MEDIUM","-","Explicit workflow token defaults missing")
        for jid,job in jobs.items():
            if not isinstance(job,dict):
                raise ValueError("job must be a mapping")
            perms=job.get("permissions",doc.get("permissions"))
            writes=perms=="write-all" or isinstance(perms,dict) and "write" in perms.values()
            if perms=="write-all" or risky and writes:
                add("PERMISSIONS","HIGH",jid,"Overbroad or low-trust write permissions")
            elif writes:
                add("PERMISSIONS","MEDIUM",jid,"Verify narrow write scopes and trusted execution")
            if job.get("secrets")=="inherit":
                add("SECRETS","HIGH" if risky else "MEDIUM",jid,"Inherited secrets require explicit review")
            if "self-hosted" in json.dumps(job.get("runs-on")):
                manual=triggers=={"workflow_dispatch"}
                read_only="permissions" in doc and perms!="write-all" and not writes
                if not (manual and read_only and not write_step(job)):
                    add("RUNNER","HIGH",jid,"Self-hosted runner requires a manual-only trigger, a read-only token and no write step")
            if "uses" not in job and "timeout-minutes" not in job:
                add("TIMEOUT","MEDIUM",jid,"Bound job execution time")
            if re.search(r"deploy|release|publish",str(jid)+str(job.get("name","")),re.I) and "environment" not in job:
                add("ENVIRONMENT","MEDIUM",jid,"Deploy-like job lacks declared environment; verify actual settings separately")
            if job.get("uses") and not str(job["uses"]).startswith("./") and not PIN.fullmatch(str(job["uses"])):
                add("PIN","HIGH",jid,"Reusable workflow must use full commit SHA")
            if risky and "secrets." in json.dumps(job):
                add("SECRETS","HIGH",jid,"Secrets exposed to low-trust-trigger job")
            steps=job.get("steps",[])
            if not isinstance(steps,list):
                raise ValueError("steps must be a list")
            for step in steps:
                if not isinstance(step,dict):
                    raise ValueError("step must be a mapping")
                uses=str(step.get("uses",""))
                opts=step.get("with") or {}
                if not isinstance(opts,dict):
                    raise ValueError("step inputs must be a mapping")
                if uses and not uses.startswith("./") and not PIN.fullmatch(uses):
                    if not re.fullmatch(r"docker://.+@sha256:[0-9a-f]{64}",uses):
                        add("PIN","HIGH",jid,"Action reference is not immutable-pinned")
                if uses.startswith("actions/checkout"):
                    if str(opts.get("persist-credentials","true")).lower()!="false":
                        add("CHECKOUT","HIGH" if writes else "MEDIUM",jid,"Checkout persists token credentials")
                    if risky and re.search(r"pull_request\.head|github\.head_ref|workflow_run\.head|refs/pull/",json.dumps(opts)):
                        add("CHECKOUT","HIGH",jid,"Privileged checkout of untrusted code")
                if risky and uses.startswith("actions/download-artifact"):
                    add("ARTIFACT","HIGH",jid,"Untrusted upstream artifact crosses privileged boundary")
                if risky and (uses.startswith("actions/cache") or "cache" in opts):
                    add("CACHE","MEDIUM",jid,"Verify cache write isolation and restore trust")
                run=step.get("run","")
                if not isinstance(run,str):
                    raise ValueError("run must be text")
                if re.search(r"\$\{\{[^}]*\b(?:github\.event|github\.head_ref|inputs\.)",run):
                    add("SHELL","HIGH",jid,"Event/input expression embedded in shell; use quoted environment data")
                if risky and re.search(r"gh\s+pr\s+checkout|git\s+(?:fetch|checkout|switch)[^\n]*(?:head|pull/)",run):
                    add("CHECKOUT","HIGH",jid,"Privileged shell fetches untrusted revision")
    except Exception as exc:
        add("PARSE","HIGH","-",type(exc).__name__+": "+str(exc))
    return findings

def main():
    p=argparse.ArgumentParser();p.add_argument("directory");p.add_argument("--report",required=True);a=p.parse_args()
    root=Path(a.directory)
    paths=sorted(list(root.glob("*.yml"))+list(root.glob("*.yaml")))
    findings=[]
    if not paths:
        findings.append(dict(rule="DISCOVERY",severity="HIGH",file=str(root),job="-",message="No workflows found"))
    for path in paths:
        if path.is_symlink() or not path.is_file() or path.stat().st_size>262144:
            findings.append(dict(rule="FILE",severity="HIGH",file=str(path),job="-",message="Unsafe workflow file"))
        else:
            findings+=audit(path.read_text(encoding="utf-8"),str(path))
    commit=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    report=dict(tested_commit=commit,workflow_count=len(paths),findings=findings,
                limitations="Static patterns only; no live settings, transitive action or complete data-flow verification")
    dest=Path(a.report);dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
    raise SystemExit(1 if any(f["severity"]=="HIGH" for f in findings) else 0)

if __name__=="__main__":
    main()
