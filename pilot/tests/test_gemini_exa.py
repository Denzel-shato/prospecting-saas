import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from scripts.gemini_exa import Trial, MAX_EXA, MODEL
from vm1.ai_research import ResearchUnavailable
from vm1.assisted_research import Session
from tests.test_live_research import Fetch, ROOT

QUOTE = "We spend hours each week tracking missing artwork approvals."
OTHER = "https://ash.example/"
OWNER = "Jamie Bell Owner jamie@pine.example"


def gem(obj):
    return dict(steps=[dict(type="model_output",content=[dict(type="text",text=json.dumps(obj))])])


def exa(url=ROOT,text=QUOTE,cost=0.004):
    return dict(results=[dict(url=url,text=text)],costDollars=dict(total=cost))


class GeminiExa(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.send = Mock()
        self.trial = self.restart()

    def restart(self):
        return Trial(self.path,"fake-gemini-key","fake-exa-key",self.send)

    def test_two_stage_and_cached_replay(self):
        self.send.side_effect = [
            gem(dict(query="USA wholesale printing")),exa(),gem(dict(query="")),
            gem(dict(companies=[dict(id=1,name="Pine",reason="Lost time",verdict="investigate",
                                    sources=[dict(id=1,quote=QUOTE)])])),
            gem(dict(query="Pine print team and proof approval tools")),exa(ROOT+"team",OWNER),
            gem(dict(query="")),gem(dict(verdict="investigate",reason="Measure the hours.",
                cheaper_option="Use a reminder",question="How many per day?",sources=[],
                buyer=dict(id=2,name="Jamie Bell",role="Owner",email="jamie@pine.example",quote=OWNER)))]
        f=Fetch({ROOT:"<p>"+QUOTE+"</p>",ROOT+"team":"<p>"+OWNER+"</p>"})
        for trial in [self.trial,None]:
            if trial is None:
                trial=self.restart()
            result=Session(trial.exchange).research(set(),1,5,4,f)
            row=result["results"][0]
            self.assertEqual(row["status"],"research_only")
            self.assertEqual(row["leaders"][0]["published_email"],"jamie@pine.example")
            self.assertEqual(row["commercial"]["priority"],"hold")
            self.assertEqual(trial.usage()["exa_reported_usd"],"0.008")
        self.assertEqual(self.send.call_count,8)
        for call in self.send.call_args_list:
            provider,key,body=call.args
            self.assertEqual(key,"fake-"+provider+"-key")
            if provider=="exa":
                self.assertEqual(body["type"],"lite")
                self.assertEqual(body["numResults"],10)
            else:
                self.assertFalse(body["store"])
                self.assertEqual(body["model"],MODEL)
        self.assertEqual(self.send.call_args_list[5].args[2]["includeDomains"],["pine.example"])
        self.assertNotIn("-key","".join(p.read_text() for p in self.path.glob("*.json")))

    def test_gemini_fails_before_any_search(self):
        self.send.side_effect=ResearchUnavailable("Gemini HTTP 429")
        r=Session(self.trial.exchange).research(set(),4,20,5,Fetch({}))
        self.assertEqual(self.trial.count("exa"),0)
        self.assertEqual(r["summary"]["interruption"],"Gemini HTTP 429")

    def test_bad_quote_never_triggers_enrichment(self):
        self.send.side_effect=[gem(dict(query="plants UK")),exa(),gem(dict(query="")),
            gem(dict(companies=[dict(id=1,name="Pine",reason="?",verdict="investigate",
                                     sources=[dict(id=1,quote=QUOTE)])]))]
        r=Session(self.trial.exchange).research(set(),1,5,4,Fetch({ROOT:"<p>New website</p>"}))
        self.assertEqual(r["results"][0]["failure"],"quote_mismatch")
        self.assertEqual(self.trial.count("exa"),1)

    def test_budget_survives_restart(self):
        self.send.return_value=exa()
        for i in range(MAX_EXA):
            self.trial.search("trade "+str(i),[])
        with self.assertRaises(ResearchUnavailable):
            self.restart().search("one extra",[])
        self.assertEqual(self.send.call_count,24)
        self.assertEqual(self.restart().usage()["exa_reserved_usd"],"0.096")

    def test_timeout_no_repeat(self):
        self.send.side_effect=ResearchUnavailable("timeout")
        for _ in range(2):
            with self.assertRaises(ResearchUnavailable):
                self.restart().search("trade plants",[])
        self.assertEqual(self.send.call_count,1)
        self.assertEqual(self.restart().usage()["unresolved_exa"],1)

    def test_pricing_stop_persists(self):
        self.send.return_value=exa(cost=0.007)
        for q in ("print US","hire UK"):
            with self.assertRaises(ResearchUnavailable):
                self.restart().search(q,[])
        self.assertEqual(self.send.call_count,1)

    def test_restrict_domain_and_bad_page_ids(self):
        self.send.return_value=exa(OTHER)
        pages=[]
        self.trial.search("company",pages,"pine.example")
        self.assertEqual(pages,[])
        for index in (True,-1,0,1):
            with self.assertRaises(ResearchUnavailable):
                self.trial.bind({"id":index},[])

    def test_twenty_business_simulation(self):
        responses=[]
        snapshots={}
        for n in range(4):
            entries=[]
            companies=[]
            for j in range(5):
                url=f"https://shop{5*n+j}.example/"
                entries.append(dict(url=url,text=QUOTE))
                snapshots[url]="<p>"+QUOTE+"</p>"
                companies.append(dict(name=f"Shop {5*n+j}",id=j+1,reason="fixture",
                                      verdict="investigate" if not j else "uncertain",
                                      sources=[dict(id=j+1,quote=QUOTE)]))
            responses.extend([gem(dict(query=f"region {n}")),dict(results=entries,costDollars=dict(total=.004)),
                              gem(dict(query="")),gem(dict(companies=companies)),
                              gem(dict(query=f"shop {n} solutions")),exa(entries[0]["url"]),
                              gem(dict(query="")),gem(dict(verdict="uncertain",reason="Insufficient evidence",
                              cheaper_option="Reminders",question="How many?",sources=[],buyer=dict(id=0)))])
        self.send.side_effect=responses
        r=Session(self.trial.exchange).research(set(),4,20,5,Fetch(snapshots))
        self.assertEqual(r["summary"]["domains"],20)
        self.assertEqual(r["summary"]["challenged"],4)
        self.assertEqual(r["summary"]["outcomes"],{"uncertain":16,"commercial_hold":4})
        self.assertEqual(self.trial.count("exa"),8)
        self.assertFalse(r["summary"]["incomplete"])
