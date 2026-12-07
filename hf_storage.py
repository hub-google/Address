"""Publish verified government and explicitly attributed OA fallback datasets."""
import hashlib, json, os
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
    # Keep failed downloads out of publication; verify every referenced raw file.
    from huggingface_hub import CommitOperationAdd
    existing=set(api.list_repo_files(repo_id=repo,repo_type="dataset"))
    ops=[CommitOperationAdd(path_in_repo="Address/report.json",path_or_fileobj=report)]
    missing=[]
    def add_raw(row,entry,kind):
        p=Path(entry["file"])
        digest=entry.get("sha256")
        if not digest: raise RuntimeError("source audit missing SHA256: "+row["city"])
        remote="Address/Raw/"+kind+"/"+row["city"]+"/"+digest[:16]+"-"+p.name
        if remote in existing:return
        if not p.is_file():
            missing.append({"city":row["city"],"path":remote});return
        with p.open("rb") as f:
            actual=hashlib.file_digest(f,"sha256").hexdigest()
        if actual!=digest:raise RuntimeError("raw SHA256 mismatch: "+row["city"])
        ops.append(CommitOperationAdd(path_in_repo=remote,path_or_fileobj=p))
    for row in data["sources"]:
        if row["status"] not in ("imported","partial_imported"): continue
        for entry in row.get("files",[]):
            add_raw(row,entry,row["source"].get("source_kind","government"))
        for entry in ("raw","data"):
            if row.get(entry):add_raw(row,row[entry],"government")
    if data["total_distinct"]:
        ops.append(CommitOperationAdd(path_in_repo="Address/DB/address.sqlite",path_or_fileobj=root/"address.sqlite"))
    if len(ops)==1: raise SystemExit("no actual source files eligible for HF upload")
    result=api.create_commit(repo_id=repo,repo_type="dataset",operations=ops,commit_message="Address: verified doorplates and source attribution")
    print("HF_PUBLISHED "+str(result.commit_url))
    files=api.list_repo_files(repo_id=repo,repo_type="dataset")
    for op in ops:
        if op.path_in_repo not in files: raise RuntimeError("HF verification failed: "+op.path_in_repo)
    print("HF_VERIFIED_DB_AND_UPLOADED_FILES "+str(len(ops))+" files")
    summary=os.environ.get("GITHUB_STEP_SUMMARY")
    if missing:
        message="HF raw backup incomplete: "+json.dumps(missing,ensure_ascii=False)
        print("::warning::"+message)
        if summary:
            with open(summary,"a",encoding="utf-8") as f:f.write("\n### HF DB 已備份；原始檔仍缺 "+str(len(missing))+" 個，需全量重抓補齊\n")
        raise RuntimeError(message)
    if summary:
        with open(summary,"a",encoding="utf-8") as f:f.write("\n### HF DB、報告及原始檔備份已驗證\n")
    print("HF_COMPLETE_BACKUP_VERIFIED")
if __name__=="__main__": main()
