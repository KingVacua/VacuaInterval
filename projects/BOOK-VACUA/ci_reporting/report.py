"""Read-only coordinated CI evidence. Reports are diagnostics, not approval.
No cross-run artifact execution, external writes or automatic baseline reset.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import time
import unittest
import xml.etree.ElementTree as ET

LANES=("security","regression","freshness")
SPECS={
    "regression":("projects/BOOK-VACUA/storyflow",{
        "test_storyflow":22,"test_intake":5,"test_resolver_safeguards":22,
        "test_record_isolation":6,"test_sar_strict":8,"test_ledger_guards":7}),
    "security":("projects/BOOK-VACUA/security_audit",{"test_audit":15}),
    "freshness":("projects/BOOK-VACUA/adaptive/review_watch",{})}

def redact(text):
    text=re.sub(r"(?i)(bearer\s+)[A-Za-z0-9_.~+/-]+",r"\1[REDACTED]",str(text))
    return re.sub(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b","[REDACTED]",text)

def fingerprint(test_id,kind):
    return hashlib.sha256((str(test_id)+"\0"+str(kind)).encode()).hexdigest()

class Result(unittest.TextTestResult):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self.cases=[];self.started={}
    def startTest(self,test):
        self.started[test.id()]=time.monotonic();super().startTest(test)
    def record(self,test,status,detail=""):
        self.cases.append({"id":test.id(),"status":status,
            "seconds":max(0,time.monotonic()-self.started.get(test.id(),time.monotonic())),
            "detail":redact(detail)[:8192],"fingerprint":fingerprint(test.id(),status)})
    def addSuccess(self,test):super().addSuccess(test);self.record(test,"PASS")
    def addFailure(self,test,err):super().addFailure(test,err);self.record(test,"FAIL",self._exc_info_to_string(err,test))
    def addError(self,test,err):super().addError(test,err);self.record(test,"ERROR",self._exc_info_to_string(err,test))
    def addSkip(self,test,reason):super().addSkip(test,reason);self.record(test,"SKIP",reason)
    def addExpectedFailure(self,test,err):super().addExpectedFailure(test,err);self.record(test,"XFAIL",self._exc_info_to_string(err,test))
    def addUnexpectedSuccess(self,test):super().addUnexpectedSuccess(test);self.record(test,"XPASS")
    def addSubTest(self,test,subtest,err):
        super().addSubTest(test,subtest,err)
        if err is not None:self.record(subtest,"FAIL" if issubclass(err[0],test.failureException) else "ERROR",self._exc_info_to_string(err,test))

def flatten(suite):
    for item in suite:
        if isinstance(item,unittest.TestSuite):yield from flatten(item)
        else:yield item

def run_tests(lane):
    root,minimum=SPECS[lane];loader=unittest.TestLoader()
    suite=loader.discover(root,pattern="test_*.py")
    items=list(flatten(suite));counts={}
    for test in items:
        module=test.__class__.__module__.split(".")[-1]
        counts[module]=counts.get(module,0)+1
    if loader.errors:raise ValueError("test import failed: "+redact("\n".join(loader.errors)))
    if not items or lane=="freshness" and len(items)<20:
        raise ValueError("required tests missing")
    for module,count in minimum.items():
        if counts.get(module,0)<count:raise ValueError("required suite missing: "+module)
    stream=io.StringIO()
    result=unittest.TextTestRunner(stream=stream,verbosity=2,resultclass=Result).run(suite)
    passed=result.wasSuccessful() and not result.skipped and not result.expectedFailures
    return {"status":"PASS" if passed else "FAIL","tests_run":result.testsRun,
        "failures":len(result.failures),"errors":len(result.errors),"skipped":len(result.skipped),
        "expected_failures":len(result.expectedFailures),"counts":counts,"cases":result.cases},redact(stream.getvalue())

def command(args):
    try:
        r=subprocess.run(args,capture_output=True,text=True,timeout=180)
        return {"status":"PASS" if r.returncode==0 else "FAIL","exit_code":r.returncode},redact(r.stdout+r.stderr)
    except subprocess.TimeoutExpired:
        return {"status":"ERROR","error":"command timeout"},"Command exceeded 180 seconds."

def identity():
    commit=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
    return {"tested_commit":commit,"run_id":os.environ.get("GITHUB_RUN_ID","local"),
        "run_attempt":os.environ.get("GITHUB_RUN_ATTEMPT","1"),"event":os.environ.get("GITHUB_EVENT_NAME","local")}

def junit(report,path):
    cases=report.get("tests",{}).get("cases",[])
    if report["status"]!="PASS" and not any(c["status"]!="PASS" for c in cases):
        cases=cases+[{"id":report["lane"]+".pipeline","status":"ERROR","detail":report.get("error","lane command or setup failed"),"seconds":0}]
    suite=ET.Element("testsuite",name=report["lane"],tests=str(len(cases)),
        failures=str(sum(c["status"] in ("FAIL","XPASS") for c in cases)),
        errors=str(sum(c["status"]=="ERROR" for c in cases)))
    for case in cases:
        node=ET.SubElement(suite,"testcase",name=case["id"],time=str(round(case.get("seconds",0),6)))
        if case["status"] in ("FAIL","ERROR","XPASS"):
            ET.SubElement(node,"error" if case["status"]=="ERROR" else "failure").text=case.get("detail",case["status"])
        elif case["status"] in ("SKIP","XFAIL"):
            ET.SubElement(node,"skipped").text=case.get("detail",case["status"])
    ET.ElementTree(suite).write(path,encoding="utf-8",xml_declaration=True)

def run_lane(lane,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    report={"schema_version":1,"lane":lane,"status":"INCOMPLETE",**identity(),
            "python":platform.python_version(),"stages":{},"note":"No runtime, approval or deployment certification."}
    target=out/"report.json";target.write_text(json.dumps(report,indent=2))
    try:
        tests,log=run_tests(lane);report["tests"]=tests
        report["stages"]["tests"]=tests["status"];(out/"tests.log").write_text(log)
        if lane=="security":
            result,log=command([sys.executable,"projects/BOOK-VACUA/security_audit/audit.py",".github/workflows","--report",str(out/"findings.json")])
            report["stages"]["workflow_scan"]=result["status"];(out/"scan.log").write_text(log)
        if lane=="freshness":
            result,log=command([sys.executable,"projects/BOOK-VACUA/adaptive/review_watch/review_watch.py"])
            report["stages"]["review_checkpoint"]=result["status"];(out/"freshness.log").write_text(log)
            evidence=Path("review-watch-report.json")
            if evidence.is_file() and not evidence.is_symlink():(out/"freshness-evidence.json").write_text(evidence.read_text())
        report["status"]="PASS" if all(v=="PASS" for v in report["stages"].values()) else "FAIL"
    except Exception as exc:
        report["status"]="ERROR";report["error"]=redact(type(exc).__name__+": "+str(exc))[:8192]
    target.write_text(json.dumps(report,indent=2));junit(report,out/"junit.xml")
    summary=f"## {lane}: {report['status']}\n\nCommit: `{report['tested_commit']}`\n\nStages: `{json.dumps(report['stages'])}`\n"
    (out/"summary.md").write_text(summary)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as f:f.write(summary)
    print(summary)
    return 0 if report["status"]=="PASS" else 1

def load_report(path):
    path=Path(path)
    if path.is_symlink() or path.stat().st_size>1048576:raise ValueError("unsafe report")
    data=json.loads(path.read_text())
    if type(data) is not dict or data.get("schema_version")!=1 or data.get("lane") not in LANES:
        raise ValueError("unsupported report")
    if data.get("status") not in ("PASS","FAIL","ERROR","INCOMPLETE"):raise ValueError("invalid report state")
    return data

def aggregate(directory,expected,job_states):
    reports={};problems=[]
    for path in Path(directory).rglob("report.json"):
        try:
            r=load_report(path)
            if any(r.get(k)!=expected[k] for k in ("tested_commit","run_id","run_attempt")):
                raise ValueError("report identity mismatch")
            if r["lane"] in reports:raise ValueError("duplicate lane")
            reports[r["lane"]]=r
        except Exception as exc:problems.append(redact(str(exc)))
    for lane in LANES:
        if lane not in reports:problems.append("missing lane: "+lane)
        if job_states.get(lane)!="success":problems.append("job not successful: "+lane)
    passed=not problems and all(r["status"]=="PASS" for r in reports.values())
    return {"schema_version":1,**expected,"status":"PASS" if passed else "FAIL", "problems":problems,
        "lanes":{k:{"status":v["status"],"tests_run":v.get("tests",{}).get("tests_run",0),
                   "failures":v.get("tests",{}).get("failures",0),"errors":v.get("tests",{}).get("errors",0)} for k,v in reports.items()}}

def compare(previous,current):
    if previous.get("schema_version")!=1 or current.get("schema_version")!=1 or previous.get("lane")!=current.get("lane"):
        raise ValueError("incompatible history")
    failures=lambda r:{c["fingerprint"] for c in r.get("tests",{}).get("cases",[]) if c["status"]!="PASS"}
    before,after=failures(previous),failures(current)
    return {"new":sorted(after-before),"persistent":sorted(after&before),"absent_in_current":sorted(before-after),
            "note":"Absence is not proof of repair; tests may have changed. Diagnostic comparison only."}

def main():
    ap=argparse.ArgumentParser();sub=ap.add_subparsers(dest="mode",required=True)
    run=sub.add_parser("run");run.add_argument("lane",choices=LANES);run.add_argument("--out",required=True)
    merge=sub.add_parser("aggregate");merge.add_argument("directory");merge.add_argument("--out",required=True)
    diff=sub.add_parser("compare");diff.add_argument("previous");diff.add_argument("current");diff.add_argument("--out",required=True)
    a=ap.parse_args()
    if a.mode=="run":return run_lane(a.lane,a.out)
    if a.mode=="compare":
        result=compare(load_report(a.previous),load_report(a.current))
    else:
        result=aggregate(a.directory,identity(),json.loads(os.environ.get("CI_JOB_STATES","{}")))
    out=Path(a.out);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,indent=2))
    text="## Coordinated CI evidence\n\n```json\n"+json.dumps(result,indent=2)+"\n```\n"
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a") as f:f.write(text)
    print(text);return 1 if result.get("status")=="FAIL" else 0

if __name__=="__main__":sys.exit(main())
