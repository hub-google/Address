"""GitHub OIDC runner for Address web batch submissions.

Claims encrypted batch envelopes from the Supabase Edge Function using a
short-lived GitHub Actions OIDC assertion (never a browser secret) and
dispatches `.github/workflows/google-batch-web.yml` with `${{ github.token }}`.
"""
import json
import os
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

REPO = "lab-google/Address"
EDGE = "https://unapiwajmgqqtdkixaab.supabase.co/functions/v1/address-web-commands"
WORKFLOW = "google-batch-web.yml"


def runner_jwt():
    url = os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"]
    sep = "&" if "?" in url else "?"
    req = Request(
        url + sep + "audience=address-web-commands",
        headers={"Authorization": "Bearer " + os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"]},
    )
    with urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))["value"]


def edge(method, path, payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {
        "Authorization": "Bearer " + runner_jwt(),
        "Accept": "application/json",
    }
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = Request(EDGE + path, data=data, method=method, headers=headers)
    try:
        with urlopen(req, timeout=45) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except HTTPError as exc:
        raise RuntimeError(f"Edge {path} HTTP {exc.code}") from exc


def gh_api(method, path, token, payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {
        "Authorization": "Bearer " + token,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "address-web-command-runner/1.0",
    }
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = Request(
        f"https://api.github.com/repos/{REPO}/{path.lstrip('/')}",
        data=data,
        method=method,
        headers=headers,
    )
    with urlopen(req, timeout=30) as resp:
        raw = resp.read()
        return json.loads(raw.decode("utf-8")) if raw else {}


def find_run_id(job_id, token):
    expected_title = f"Address batch {job_id}"
    for _ in range(4):
        time.sleep(3)
        data = gh_api(
            "GET",
            f"actions/workflows/{WORKFLOW}/runs?event=workflow_dispatch&per_page=15",
            token,
        )
        for run in data.get("workflow_runs") or []:
            if run.get("display_title") == expected_title:
                return run.get("id")
    return None


def main():
    token = os.environ["GH_TOKEN"]
    rows = edge("POST", "/claim", payload={}).get("commands") or []
    print(f"Address web runner: claimed {len(rows)} job(s)")
    failed = 0
    for row in rows:
        cmd_id = row["id"]
        job_id = row["job_id"]
        try:
            gh_api(
                "POST",
                f"actions/workflows/{WORKFLOW}/dispatches",
                token,
                payload={
                    "ref": "main",
                    "inputs": {"job_id": job_id, "envelope": row["envelope"]},
                },
            )
            run_id = find_run_id(job_id, token)
            edge("POST", "/finish", payload={"id": cmd_id, "ok": True, "run_id": run_id})
            print(f"Job {job_id}: dispatched (run_id={run_id})")
        except Exception as exc:
            failed += 1
            err_name = type(exc).__name__
            print(f"Job {job_id}: failed ({err_name})")
            try:
                edge("POST", "/finish", payload={"id": cmd_id, "ok": False, "error": err_name})
            except Exception:
                print(f"Job {job_id}: could not report failure")
    if failed:
        raise SystemExit(f"{failed} job(s) failed to dispatch")


if __name__ == "__main__":
    main()
