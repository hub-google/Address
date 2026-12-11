"""Run once by repository administrator with an authenticated GitHub CLI.
Requires: pip install cryptography
Usage: python google-batch/setup_keys.py
"""
import base64
import json
import subprocess
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

REPO="lab-google/Address"
path="repos/"+REPO+"/contents/google-batch/public-key.json"
existing=subprocess.run(["gh","api",path+"?ref=main"],capture_output=True,text=True)
if existing.returncode==0:
    raise SystemExit("Public key already exists; do not rotate while jobs are active.")
private=rsa.generate_private_key(public_exponent=65537,key_size=3072)
pem=private.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption())
public=private.public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
subprocess.run(["gh","secret","set","ADDRESS_BATCH_PRIVATE_KEY","--repo",REPO],input=pem,check=True)
data=json.dumps({"spki":base64.b64encode(public).decode()}).encode()
payload={"message":"Configure batch public encryption key","content":base64.b64encode(data).decode(),"branch":"main"}
subprocess.run(["gh","api","--method","PUT",path,"--input","-"],input=json.dumps(payload).encode(),stdout=subprocess.DEVNULL,check=True)
print("Encryption configured. No private key published.")
