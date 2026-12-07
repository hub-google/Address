"""Publish verified government and explicitly attributed OA fallback datasets."""
import json, os
from pathlib import Path
from huggingface_hub import HfApi
def main():
    token=os.environ.get("HF_TOKEN")
    if not token: raise SystemExit("HF_TOKEN is not configured in this repository")
    repo=os.environ.get("HF_DATASET_REPO") or "hub-google/Address"
    api=HfApi(token=token)
    api.create_repo(repo_id=repo,repo_type="dataset",private=True,exist_ok=True)
    root=Path("data"); report=root/"real-report.json"
    if not report.exists(): raise SystemExit("missing source audit")
    data=json.loads(report.read_text(encoding="utf-8"))
    # Keep failed downloads out of publication, include validated source metadata.
    from huggingface_hub import CommitOperationAdd
    ops=[CommitOperationAdd(path_in_repo="Address/report.json",path_or_fileobj=report)]
    for row in data["sources"]:
        if row["status"] not in ("imported","partial_imported"): continue
        for entry in row.get("files",[]):
            p=Path(entry["file"])
            if p.is_file():
                kind=row["source"].get("source_kind","government")
                ops.append(CommitOperationAdd(path_in_repo="Address/Raw/"+kind+"/"+row["city"]+"/"+entry["sha256"][:16]+"-"+p.name,path_or_fileobj=p))
        for entry in ("raw","data"):
            if row.get(entry):
                p=Path(row[entry]["file"])
                if p.is_file():ops.append(CommitOperationAdd(path_in_repo="Address/Raw/government/"+row["city"]+"/"+p.name,path_or_fileobj=p))
    if data["total_distinct"]:
        ops.append(CommitOperationAdd(path_in_repo="Address/DB/address.sqlite",path_or_fileobj=root/"address.sqlite"))
    if len(ops)==1: raise SystemExit("no actual source files eligible for HF upload")
    result=api.create_commit(repo_id=repo,repo_type="dataset",operations=ops,commit_message="Address: verified doorplates and source attribution")
    print("HF_PUBLISHED "+str(result.commit_url))
    files=api.list_repo_files(repo_id=repo,repo_type="dataset")
    for op in ops:
        if op.path_in_repo not in files: raise RuntimeError("HF verification failed: "+op.path_in_repo)
    print("HF_VERIFIED "+str(len(ops))+" files")
if __name__=="__main__": main()
