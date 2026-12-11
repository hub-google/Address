"""Check the deployed page using a real public-fixture result from GitHub."""
import base64,hashlib,json,uuid
from pathlib import Path
from playwright.sync_api import sync_playwright
from git_runner import open_seal

run="48747849307"
id="58b609cb-8ba6-486c-ab9d-d45d1f50da83"
key=hashlib.sha256(("address-public-test:"+run).encode()).digest()
site="https://lab-google.github.io/Address/google-batch/"
raw="https://raw.githubusercontent.com/lab-google/Address/google-batch-results/jobs/"+id+".json"
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True)
    ctx=browser.new_context(accept_downloads=True,viewport={"width":1280,"height":900})
    page=ctx.new_page()
    r=page.request.get(raw)
    assert r.ok, "Published result is unavailable"
    expected=open_seal(key,id,r.json())
    job={"id":id,"key":base64.b64encode(key).decode(),"total":2,"started":0,"run":int(run)}
    page.add_init_script("sessionStorage.setItem('addressJob', "+json.dumps(json.dumps(job))+");")
    page.goto(site,wait_until="domcontentloaded",timeout=60000)
    page.locator("#results").wait_for(state="visible",timeout=60000)
    assert page.locator("thead th").all_text_contents()==["地址","正規化後地址","緯度","經度"]
    rows=page.locator("#rows tr")
    assert rows.count()==2
    for i,r in enumerate(expected["rows"]):
        assert rows.nth(i).locator("td").all_text_contents()==["" if x is None else str(x) for x in r]
    with page.expect_download() as event:
        page.locator("#csv").click()
    event.value.save_as("address-ui-smoke.csv")
    import csv
    with open("address-ui-smoke.csv",encoding="utf-8-sig",newline="") as f:
        exported=list(csv.reader(f))
    assert exported[0]==["地址","正規化後地址","緯度","經度"]
    assert exported[1:]==[["" if x is None else str(x) for x in r] for r in expected["rows"]]
    page.screenshot(path="address-ui-smoke.png",full_page=True)
    print("LIVE_PAGE_RESULT_AND_CSV verified",len(expected["rows"]),"rows, matched",expected["matched"])
    browser.close()
