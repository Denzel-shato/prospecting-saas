"""Offline browser regression: CHROMIUM=/path/to/chromium python smoke_quick_send.py, after npm run build."""
from playwright.sync_api import sync_playwright
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import os,sys
sys.path.insert(0,str(Path.cwd()))
import server, delivery
from test_server import example
with TemporaryDirectory() as tmp, sync_playwright() as p:
    q=delivery.Queue(delivery.GmailConfig("fake","fake",delivery.OWNER,"hello@example.com",database_path=str(Path(tmp)/"ledger.db")))
    q.suppression.path.touch()
    with patch.object(server,"DB",Path(tmp)/"app.db"),patch.object(server,"QUEUE",q):
        batch=example("one.example")
        batch["items"] += [example(d)["items"][0] for d in ("two.example","three.example","four.example")]
        for i, item in enumerate(batch["items"]):
            item["company"]=["Alpha","Bravo","Charlie","Delta"][i]
            item["contact"]["name"]="Owner"
        server.write(dict(rev=0,action=dict(kind="import",batch=batch)))
        server.write(dict(rev=1,action=dict(kind="review",stage="shortlist",domains=[r["domain"] for r in batch["items"]])))
        browser=p.chromium.launch(executable_path=os.getenv("CHROMIUM"),args=["--no-sandbox"])
        page=browser.new_page(viewport={"width":1440,"height":900})
        page.set_default_timeout(5000)
        errors=[]; actions=[]; dialogs=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.add_init_script("localStorage.setItem('pr.intro','off');localStorage.setItem('pr.motion','off')")
        html=Path("dist/index.html").read_text().replace("<head>",'<head><meta name="nightjar-server" content="1">')
        page.route("http://127.0.0.1:8765/",lambda r:r.fulfill(body=html,content_type="text/html"))
        def api(route):
            if route.request.method=="GET":
                route.fulfill(json=server.read());return
            data=route.request.post_data_json
            actions.append(data["action"])
            try: route.fulfill(json=server.write(data))
            except Exception as e: route.fulfill(status=getattr(e,"status_code",500),json={"detail":str(e)})
        page.route("**/api/workspace",api)
        page.route("**/api/**",lambda r:r.fulfill(json={}) if not r.request.url.endswith("/api/workspace") else r.fallback())
        accept=[False]
        def confirm(d):
            dialogs.append(d.message)
            if accept[0]: d.accept()
            else: d.dismiss()
        page.on("dialog",confirm)
        page.goto("http://127.0.0.1:8765/")
        page.get_by_role("button",name="Shortlist",exact=False).first.click()
        assert page.get_by_role("button",name="Send all (4)",exact=True).is_visible()
        page.get_by_role("button",name="Send email to Alpha",exact=True).click()
        assert not actions and len(dialogs)==1
        dialogs.clear()
        accept[0]=True
        page.get_by_role("button",name="Send email to Alpha",exact=True).click()
        page.wait_for_function("document.body.innerText.includes('Queued')")
        assert actions[0]["kind"]=="send_shortlisted" and len(actions[0]["items"])==1
        assert len(dialogs)==1 and "owner@one.example" in dialogs[0]
        page.get_by_role("button",name="Outbox",exact=False).first.click()
        assert page.get_by_role("button",name="Send all (3)",exact=True).is_visible()
        page.get_by_role("checkbox",name="Select Bravo",exact=True).check()
        page.get_by_role("button",name="Send selected (1)",exact=True).click()
        page.get_by_role("button",name="Ready to send",exact=False).click()
        assert page.get_by_role("button",name="Send all (2)",exact=True).is_visible()
        page.get_by_role("button",name="Send all (2)",exact=True).click()
        page.wait_for_function("document.body.innerText.includes('No emails ready to send') || document.body.innerText.includes('Delivery locked')")
        assert len(actions)==3 and len(actions[1]["items"])==1 and len(actions[2]["items"])==2
        assert len(dialogs)==3 and "owner@two.example" in dialogs[1] and "owner@three.example" in dialogs[2] and "owner@four.example" in dialogs[2]
        assert all("reported" not in e for e in server.read()["edits"].values())
        assert not errors,errors
        browser.close()
        print("PASS: shortlist row immediate send + Outbox send selected and all, one confirmation each; no mail was sent.")
