"""Bounded same-scope historical diagnostics from GitHub artifacts; not approval.
No remote code execution. Requires gh CLI and actions:read at runtime.
"""
import argparse
from collections import Counter
import io
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import time
from urllib.parse import quote
import zipfile

LANES=("security","regression","freshness")
LIMIT=16*1024*1024
WORKFLOW="book-vacua-storyflow-tests.yml"


def gh(endpoint,binary=False):
    if not endpoint.startswith("repos/") or ".." in endpoint:
        raise ValueError("invalid API endpoint")
    with tempfile.TemporaryFile() as output,tempfile.TemporaryFile() as error:
        p=subprocess.Popen(["gh","api","--method","GET",endpoint],stdout=output,stderr=error)
        start=time.monotonic()
        try:
            while p.poll() is None:
                if time.monotonic()-start>30 or os.fstat(output.fileno()).st_size>LIMIT or os.fstat(error.fileno()).st_size>65536:
                    raise ValueError("API time or size limit")
                time.sleep(0.05)
            if p.returncode:raise ValueError("GitHub API unavailable")
            output.seek(0);raw=output.read(LIMIT+1)
            if len(raw)>LIMIT:raise ValueError("API response too large")
        finally:
            if p.poll() is None:p.kill();p.wait()
    return raw if binary else json.loads(raw)


def read_report(raw,lane,run):
    if len(raw)>LIMIT:raise ValueError("archive too large")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist()
        if len(infos)>100:raise ValueError("too many archive members")
        names=set();total=0
        for item in infos:
            name=item.filename
            if name in names or name.startswith("/") or "\\" in name or any(x in ("", ".", "..") for x in name.split("/")):
                raise ValueError("unsafe archive path")
            names.add(name);total+=item.file_size
            kind=stat.S_IFMT(item.external_attr>>16)
            if kind not in (0,stat.S_IFREG) or item.flag_bits&1 or total>LIMIT:
                raise ValueError("unsafe archive member")
        candidates=[x for x in infos if x.filename=="report.json"]
        if len(candidates)!=1 or candidates[0].file_size>1048576:
            raise ValueError("report missing or too large")
        report=json.loads(z.read(candidates[0]))
    if (type(report) is not dict or type(report.get("schema_version")) is not int or
        report["schema_version"]!=1 or report.get("lane")!=lane or
        report.get("run_id")!=str(run["id"]) or report.get("run_attempt")!=str(run.get("run_attempt",1)) or
        not re.fullmatch(r"[0-9a-f]{40}",str(report.get("tested_commit","")))):
        raise ValueError("historical report identity mismatch")
    observations(report)
    return report


def observations(report):
    status=report.get("status")
    if status not in ("PASS","FAIL","ERROR","INCOMPLETE"):
        raise ValueError("invalid report status")
    cases=report.get("tests",{}).get("cases",[])
    if type(cases) is not list or len(cases)>10000:raise ValueError("invalid case list")
    seen={};rank={"PASS":0,"SKIP":1,"XFAIL":2,"XPASS":3,"FAIL":4,"ERROR":5,"INCOMPLETE":6}
    for case in cases:
        if type(case) is not dict or type(case.get("id")) is not str or not 0<len(case["id"])<=2048 or case.get("status") not in rank:
            raise ValueError("invalid test observation")
        key=case["id"];value=case["status"]
        if key not in seen or rank[value]>rank[seen[key]]:seen[key]=value
    stages=report.get("stages",{})
    if type(stages) is not dict:raise ValueError("invalid stage map")
    for key,value in stages.items():
        if key not in ("tests","workflow_scan","review_checkpoint") or value not in ("PASS","FAIL","ERROR","INCOMPLETE"):
            raise ValueError("invalid stage")
        seen["stage:"+key]=value
    seen["lane:"+report["lane"]]=status
    return seen


def compare_window(current,prior):
    now=observations(current)
    previous=observations(prior[0]) if prior else {}
    failing=lambda values:{key for key,value in values.items() if value in ("FAIL","ERROR","XPASS")}
    after,before=failing(now),failing(previous)
    snapshots=[current]+prior;rows=[]
    for key in sorted(after):
        occurrences=[];streak=0
        for index,r in enumerate(snapshots):
            value=observations(r).get(key)
            if value in ("FAIL","ERROR","XPASS"):
                occurrences.append(str(r["run_id"]))
                if streak==index:streak+=1
        rows.append(dict(id=key,current_status=now[key],observed_failure_count=len(occurrences),
                         consecutive_observed_runs=streak,first_seen_in_window=occurrences[-1],last_seen=str(current["run_id"])))
    return dict(baseline="AVAILABLE" if prior else "NO_BASELINE",prior_reports=len(prior),
        new_failures=sorted(after-before) if prior else [],
        unbaselined_failures=sorted(after) if not prior else [],recurring_failures=sorted(after&before),
        observed_pass_after_failure=sorted(key for key in before if now.get(key)=="PASS"),
        no_longer_observed=sorted(key for key in before if key not in now),failures=rows,
        note="Bounded observation window, not lifetime totals. A pass is observed behavior, not proof of a permanent repair.")


def same_scope(run,event,branch,pr,repository_id,current_run):
    return (str(run.get("id"))!=str(current_run) and run.get("event")==event and
            run.get("head_branch")==branch and run.get("status")=="completed" and
            str((run.get("head_repository") or {}).get("id"))==str(repository_id) and
            (event!="pull_request" or pr in [x.get("number") for x in run.get("pull_requests",[])]))


def track(directory,api=gh):
    repo=os.environ["GITHUB_REPOSITORY"]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",repo):raise ValueError("invalid repository")
    event=os.environ["GITHUB_EVENT_NAME"]
    branch=os.environ.get("GITHUB_HEAD_REF") or os.environ["GITHUB_REF_NAME"]
    current_run=os.environ["GITHUB_RUN_ID"];attempt=os.environ.get("GITHUB_RUN_ATTEMPT","1")
    event_data=json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    pr=event_data.get("number") if event=="pull_request" else None
    report={"schema_version":1,"history_status":"AVAILABLE","run_id":current_run,"run_attempt":attempt,
            "scope":{"repository":repo,"workflow":WORKFLOW,"event":event,"branch":branch,"pr":pr},
            "retention":"14-day artifacts; at most 30 candidate runs and five prior reports per lane", "lanes":{},"gaps":[]}
    if event not in ("push","pull_request","workflow_dispatch"):raise ValueError("unsupported event")
    endpoint=f"repos/{repo}/actions/workflows/{WORKFLOW}/runs?status=completed&per_page=30&branch={quote(branch,safe='')}&event={event}"
    runs=api(endpoint).get("workflow_runs",[])
    selected=[r for r in runs if same_scope(r,event,branch,pr,os.environ["GITHUB_REPOSITORY_ID"],current_run)
              and int(r["id"])<int(current_run)]
    selected.sort(key=lambda r:int(r["id"]),reverse=True)
    histories={lane:[] for lane in LANES}
    deadline=time.monotonic()+90
    for run in selected:
        if time.monotonic()>deadline:
            report["gaps"].append("history collection time budget reached");break
        if all(len(x)>=5 for x in histories.values()):break
        try:
            listing=api(f"repos/{repo}/actions/runs/{run['id']}/artifacts?per_page=100")
            if listing.get("total_count",0)>100:report["gaps"].append("artifact listing truncated: "+str(run["id"]))
            artifacts=listing.get("artifacts",[])
            for lane in LANES:
                if len(histories[lane])>=5:continue
                expected=f"book-vacua-ci-{lane}-{run['id']}-{run.get('run_attempt',1)}"
                matches=[a for a in artifacts if a.get("name")==expected and not a.get("expired")]
                if len(matches)!=1:
                    report["gaps"].append(f"{run['id']}:{lane}: artifact unavailable");continue
                artifact=matches[0]
                if artifact.get("size_in_bytes",LIMIT+1)>LIMIT:raise ValueError("artifact exceeds budget")
                raw=api(f"repos/{repo}/actions/artifacts/{int(artifact['id'])}/zip",binary=True)
                histories[lane].append(read_report(raw,lane,run))
        except Exception as exc:
            report["gaps"].append(str(run["id"])+":"+type(exc).__name__)
    for lane in LANES:
        matches=list(Path(directory).rglob("report.json"));current=[]
        for path in matches:
            if path.is_symlink() or path.stat().st_size>1048576:continue
            value=json.loads(path.read_text())
            if value.get("lane")==lane and value.get("run_id")==current_run and value.get("run_attempt")==attempt:current.append(value)
        if len(current)!=1:
            report["lanes"][lane]={"status":"CURRENT_REPORT_UNAVAILABLE"};continue
        report["lanes"][lane]=compare_window(current[0],histories[lane])
    if report["gaps"]:report["history_status"]="PARTIAL"
    return report


def main():
    p=argparse.ArgumentParser();p.add_argument("directory");p.add_argument("--out",required=True);a=p.parse_args()
    try:report=track(a.directory)
    except Exception as exc:
        report={"schema_version":1,"history_status":"UNAVAILABLE","error":type(exc).__name__,
                "note":"No baseline inferred. Current CI results are unchanged."}
    out=Path(a.out);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(report,indent=2))
    lines=["## Historical failure observations", "", "History: "+report["history_status"], ""]
    for lane,data in report.get("lanes",{}).items():
        lines.append(f"- {lane}: baseline={data.get('baseline',data.get('status'))}; prior reports={data.get('prior_reports',0)}; recurring={len(data.get('recurring_failures',[]))}; observed passes after failure={len(data.get('observed_pass_after_failure',[]))}")
    lines.extend(["", "Diagnostic only. Missing history is not success; absent tests are not repaired tests."])
    markdown="\n".join(lines)+"\n";out.with_suffix(".md").write_text(markdown)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as f:f.write(markdown)
    print(markdown)

if __name__=="__main__":main()
