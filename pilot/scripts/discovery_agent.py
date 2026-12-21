"""Discovery only. Preview by default. --live starts or resumes one bounded pilot."""
import argparse
import fcntl
from getpass import getpass
import json
import os
import sys

from scripts.field_trial import BACKUP, ask, require
from scripts.gemini_exa import ROOT, Trial, MAX_EXA, MAX_MODEL, PRICE, S, I, obj, array, save
from vm1.ai_research import ResearchUnavailable, public_url
from vm1.canon import canonical_domain

CAP = 6
SCHEMA = obj(action=dict(type="string",enum=["search","read","finish"]),
             query=S, ids=array(I), note=S,
             finds=array(obj(id=I,name=S,quote=S,harm=S,opportunity=S,caveat=S)))
BRIEF = """Direct discovery for a software and automation consultant seeking established
SMBs and nontechnical founders with plausible $1500+ workflow problems. Choose your own
markets and searches. Seek businesses describing their OWN current recurring failures
and actual consequences. Follow promising clues or change direction when useful.
Prefer quantified harm. A firm losing hours weekly reconciling orders is promising.
Reject routine policies, hypothetical delays, customer pain described by vendors,
fixed issues, temporary spikes and physical capacity limits alone. No fillers.
Search uses one Exa request. Read up to 3 source IDs to expand indexed text at no Exa
cost. You may finish early or return zero. On the last turn finish. Keep a brief note
about what worked or failed. Use empty arrays and empty query when unused.
At any step submit only first-party admissions with one exact contiguous quote
(30-500 characters) copied from a supplied passage showing the ongoing problem and harm.
For each, give a specific software hypothesis and strongest caveat. Do not assume budget,
ownership of a problem, or buying intent. No contacts. Only use supplied source IDs."""


class Researcher(Trial):
    def call(self,provider,body):
        require(self.count("gemini")<self.ceiling,"Discovery Gemini cap reached.")
        return super().call(provider,body)


class Sources(Trial):
    def call(self,provider,body):
        result = super().call(provider,body)
        self.raw = result["results"]
        return result

    def collect(self,query,pages):
        before = len(pages)
        self.search(query,pages)
        for page in pages[before:]:
            hit = next(h for h in self.raw if isinstance(h,dict) and h.get("url")==page["url"])
            page["text"] = (hit.get("text") or "")[:12000]


def record(report,finds,excluded,cards):
    seen = {r["domain"] for r in report["candidates"]} | excluded
    errors = []
    for item in finds:
        require(isinstance(item,dict),"Invalid submission")
        i = item.get("id")
        if type(i)!=int or not 1<=i<=len(report["pages"]):
            errors.append("Invalid page ID")
            continue
        page = cards[i-1]
        domain = public_url(page["url"])
        if not domain or domain in seen:
            errors.append(f"Excluded or repeated source {i}")
            continue
        if not all(isinstance(item.get(k),str) and item[k].strip()
                   for k in ("name","quote","harm","opportunity","caveat")):
            errors.append(f"Incomplete submission {i}")
            continue
        quote = item["quote"].strip()
        if not 30<=len(quote)<=500 or not any(quote in p for p in [page["text"],*page["highlights"]]):
            errors.append(f"Quote mismatch {i}")
            continue
        report["candidates"].append(dict(domain=domain,url=page["url"],quote=quote,
            name=item["name"],harm=item["harm"],opportunity=item["opportunity"],
            caveat=item["caveat"],status="manual_review"))
        seen.add(domain)
    return errors


def run(model,exa,path,r):
    model.ceiling = r["start"]+CAP
    while not r["done"]:
        if r.get("pending"):
            exa.collect(r["pending"],r["pages"])
            r["pending"] = None
            save(path,r)
        left = r["limit"]-len(r["queries"])
        turns = min(CAP-len(r["history"]),min(MAX_MODEL,model.ceiling)-model.count("gemini"))
        require(turns>0,"Turn limit reached.")
        cards = [dict(id=p["id"],url=p["url"],title=p["title"],highlights=p["highlights"],
                      text=p["text"] if p["id"] in r["expand"] else p["text"][:450])
                 for p in r["pages"]]
        reply = ask(model,BACKUP,SCHEMA,BRIEF,turns_left=turns,searches_left=left,
                    queries=r["queries"],history=r["history"],sources=cards,
                    submitted=[x["domain"] for x in r["candidates"]])
        require(isinstance(reply.get("finds"),list),"Missing findings")
        errors = record(r,reply["finds"],exa.excluded,cards)
        action = reply.get("action")
        r["expand"] = []
        if action=="finish" or turns==1:
            r["done"] = True
        elif action=="search":
            q = reply.get("query")
            if (not left or not isinstance(q,str) or not 3<=len(q.strip())<=280 or "@" in q
                    or any(ord(c)<32 for c in q) or q.strip().lower() in [x.lower() for x in r["queries"]]):
                errors.append("Search unavailable or duplicate. Read or finish.")
            else:
                r["queries"].append(q.strip())
                r["pending"] = q.strip()
        elif action=="read":
            ids = reply.get("ids")
            if isinstance(ids,list) and 1<=len(ids)<=3 and all(
                    type(i)==int and 1<=i<=len(cards) for i in ids):
                r["expand"] = ids
            else:
                errors.append("Invalid read IDs")
        else:
            errors.append("Invalid action")
        r["history"].append(dict(action=action,note=str(reply.get("note",""))[:400],errors=errors))
        save(path,r)
    return r


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live",action="store_true")
    parser.add_argument("--searches",type=int,choices=[1,2],default=1)
    args = parser.parse_args()
    os.umask(0o077)
    phase = ROOT/"phase2"
    path = phase/"discovery-agent.json"
    require(all(p.is_file() for p in [ROOT/"usage.json",phase/"usage.json",ROOT/"report.json"]),
            "Use the existing pilot directory with intact ledgers.")
    with (ROOT/"lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        exa,model = Sources(ROOT,"",""),Researcher(phase,"","")
        prior = json.loads((ROOT/"report.json").read_text())
        require(exa.count("exa")>=prior["usage"]["exa_attempts"],"Incomplete ledger")
        excluded = ROOT.parent/"excluded.txt"
        if excluded.exists():
            exa.excluded.update(canonical_domain(x.strip()) for x in excluded.read_text().splitlines() if x.strip())
            require(None not in exa.excluded,"Invalid exclusion.")
        r = json.loads(path.read_text()) if path.exists() else dict(
            limit=min(args.searches,MAX_EXA-exa.count("exa")),history=[],queries=[],pages=[],candidates=[],expand=[],done=False,
            start=model.count("gemini"),initial_exa=exa.count("exa"))
        remaining = min(MAX_EXA-exa.count("exa"),r["limit"]-len(r["queries"])+int(bool(r.get("pending"))))
        available = min(MAX_MODEL,r["start"]+CAP)-model.count("gemini")
        print("Remaining pilot allowance",MAX_EXA-exa.count("exa"),"Exa requests")
        if r["done"]:
            print("Completed. Review",len(r["candidates"]),"candidates in",path)
            return
        print("Discovery cap",remaining,"new searches,",available,"Gemini attempts")
        if not args.live:
            return
        require(r["limit"]>0 and available>0 and remaining>=0 and not exa.usage()["unresolved_exa"],"Check remaining budget.")
        require(model.count("gemini")>=r["start"] and exa.count("exa")>=r["initial_exa"],"Ledger changed.")
        require(sys.stdin.isatty(),"Use an interactive Terminal.")
        try:
            import certifi
            os.environ["SSL_CERT_FILE"] = certifi.where()
        except ImportError:
            pass
        if input(f"Use up to {remaining} Exa searches at expected USD {PRICE} each? Type YES: ")!="YES":
            return
        model.keys["gemini"] = getpass("Free-tier Gemini key: ").strip()
        if remaining:
            exa.keys["exa"] = getpass("Exa key: ").strip()
        require(model.keys["gemini"] and (not remaining or exa.keys["exa"]),"Missing key")
        save(path,r)
        run(model,exa,path,r)
        print("Sources",len(r["pages"]),"Candidates",len(r["candidates"]),"Report",path)
        for item in r["candidates"]:
            print(json.dumps(item,ensure_ascii=True))


if __name__=="__main__":
    try:
        main()
    except ResearchUnavailable as exc:
        raise SystemExit(str(exc)) from None
