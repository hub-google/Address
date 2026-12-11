"""Private task-pool runner. Never print raw addresses, tokens, or Google responses."""
import json
import os
import sys
import time
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError
from google_address import lookup, Blocked

BASE="https://address-google-batch.ber-at.workers.dev"
AUD="address-batch-jobs"
_token=None
_token_at=0

def oidc():
    global _token,_token_at
    if not _token or time.monotonic()-_token_at>120:
        url=os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"]
        sep="&" if "?" in url else "?"
        request=Request(url+sep+urlencode({"audience":AUD}),headers={"Authorization":"Bearer "+os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"]})
        with urlopen(request,timeout=20) as r:
            _token=json.load(r)["value"]
        _token_at=time.monotonic()
    return _token

def call(action,**data):
    request=Request(BASE+"/runner/"+action,data=json.dumps(data,ensure_ascii=False).encode(),headers={"Content-Type":"application/json","Authorization":"Bearer "+oidc()},method="POST")
    try:
        with urlopen(request,timeout=30) as r:
            return json.load(r)
    except HTTPError as e:
        raise RuntimeError("Task pool "+action+" HTTP "+str(e.code)) from None

def prepare():
    data=call("prepare",job_id=os.environ.get("INPUT_JOB",""),selftest=os.environ["GITHUB_EVENT_NAME"]=="push")
    with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf-8") as f:
        print("job_id="+data["job_id"],file=f)
        print("matrix="+json.dumps(list(range(data["workers"]))),file=f)
    print("PREPARED",data["total"],"addresses;",data["workers"],"workers",flush=True)

def query():
    id=os.environ["JOB_ID"]
    worker=int(os.environ["SHARD"])
    count=0
    errors=0
    while True:
        task=call("claim",job_id=id,worker=worker)["task"]
        if not task:
            break
        reason=None
        try:
            row,status,_=lookup(task["address"],region=None)
            errors=errors+1 if status=="network_error" or status.startswith("http_5") else 0
            if errors>=3:
                reason="network"
        except Blocked as e:
            status="blocked"
            row=[task["address"],None,None,None]
            reason="schema" if "Unexpected response" in str(e) else "access"
        except Exception:
            status="error"
            row=[task["address"],None,None,None]
            errors+=1
            if errors>=3:
                reason="network"
        if reason:
            call("stop",job_id=id,reason=reason)
        call("submit",job_id=id,worker=worker,idx=task["idx"],outcome=status,normalized=row[1],lat=row[2],lng=row[3])
        count+=1
        if reason:
            print("STOP",reason,flush=True)
            break
        if count%10==0:
            print("WORKER",worker,"PROCESSED",count,flush=True)
        time.sleep(2)
    print("WORKER",worker,"FINAL",count,flush=True)

def merge():
    id=os.environ["JOB_ID"]
    data=call("merge",job_id=id)
    rows=sorted(data["rows"],key=lambda x:x["idx"])
    assert len(rows)==data["total"]
    assert [r["idx"] for r in rows]==list(range(len(rows)))
    result=call("finish",job_id=id,total=len(rows),finished=sum(r["state"]=="done" for r in rows),matched=sum(r["outcome"]=="matched" for r in rows))
    print("SUMMARY",json.dumps(result),flush=True)

if __name__=="__main__":
    try:
        {"prepare":prepare,"query":query,"merge":merge}[sys.argv[1]]()
    except Exception as e:
        print("RUNNER_FAILED",str(e) if isinstance(e,RuntimeError) else type(e).__name__,file=sys.stderr)
        sys.exit(1)
