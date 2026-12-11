"""One-time key provisioning on the repository owner's own computer.
Requires GitHub CLI (gh), authenticated as lab-google, and pip install cryptography.
Never print or commit the private key.
"""
import base64
import json
import shutil
import subprocess
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

REPO="lab-google/Address"
OWNER_ID="250279659"
SECRET="ADDRESS_BATCH_PRIVATE_KEY"
PATH="repos/"+REPO+"/contents/google-batch/public-key.json"

def gh(args, **kwargs):
    return subprocess.run(["gh",*args], **kwargs)

def main():
    if not shutil.which("gh"):
        raise SystemExit("Install GitHub CLI first: https://cli.github.com/")
    owner=gh(["api","user","--jq",".id"],capture_output=True,text=True,check=True).stdout.strip()
    if owner!=OWNER_ID:
        raise SystemExit("Switch GitHub CLI to the lab-google repository owner.")
    check=gh(["api",PATH+"?ref=main"],capture_output=True,text=True)
    if check.returncode==0:
        print("Public key already exists. Do not rotate it while jobs are active.")
        return
    if "HTTP 404" not in check.stderr:
        raise SystemExit("Could not verify public-key status; no changes made.")
    secrets=json.loads(gh(["secret","list","--repo",REPO,"--json","name"],capture_output=True,text=True,check=True).stdout)
    if any(s["name"]==SECRET for s in secrets):
        raise SystemExit("Private key exists but public key is missing. Review the existing configuration before rotating.")
    private=rsa.generate_private_key(public_exponent=65537,key_size=3072)
    pem=private.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption())
    public=private.public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
    data=json.dumps({"spki":base64.b64encode(public).decode()}).encode()
    gh(["secret","set",SECRET,"--repo",REPO],input=pem,check=True)
    payload={"message":"Configure batch public encryption key","content":base64.b64encode(data).decode(),"branch":"main"}
    try:
        gh(["api","--method","PUT",PATH,"--input","-"],input=json.dumps(payload).encode(),stdout=subprocess.DEVNULL,check=True)
    except subprocess.CalledProcessError:
        raise SystemExit("Secret set, but publishing public key failed. Do not rerun blindly. Review the orphaned key in repository settings.")
    print("Encryption configured. Private key remains in GitHub Actions Secrets.")

if __name__=="__main__":
    main()
