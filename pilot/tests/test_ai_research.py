import json
from pathlib import Path
from subprocess import CompletedProcess
import unittest
from unittest.mock import patch

from tests.test_live_research import Fetch, ROOT
from vm1.ai_research import ResearchUnavailable, public_url
from vm1.assisted_research import Session
from vm1.hosted_research import exchange
from vm1.scope_review import worksheet

QUOTE = "Sometimes approval emails go missing."
BLOCK = QUOTE + " If we lack approval, we cannot start production."
URL = ROOT + "clients/order-approval"
FIND = dict(name="Pine",url=URL,verdict="investigate",reason="Missing approvals",
            sources=[dict(url=URL,quote=QUOTE)])
REVIEW = dict(verdict="investigate",reason="Check the number of delayed approvals.",
              cheaper_option="Shared queue",question="How many delayed jobs per week?",
              buyer=None,sources=[])


def batch(*companies):
    return dict(queries=["specialty workshops accepting artwork in Wales"],companies=list(companies))


def drive(fetcher,*responses,rounds=1):
    events = []
    it = iter(responses)
    def respond(kind,**payload):
        events.append((kind,payload))
        response = next(it)
        if isinstance(response,Exception):
            raise response
        return response
    return Session(respond).research({"held.example"},rounds,5,3,fetcher),events


class AIResearch(unittest.TestCase):
    def test_unrestricted_market_and_intact_paragraph(self):
        f = Fetch({URL:"<p>"+BLOCK+"</p>"})
        r,e = drive(f,batch(FIND),REVIEW,batch(dict(FIND,url=ROOT)),rounds=2)
        self.assertEqual([k for k,_ in e],["discover","challenge","discover"])
        self.assertNotIn("options",e[0][1])
        self.assertEqual(e[2][1]["history"][0]["reviewed"],["pine.example"])
        self.assertEqual(f.calls,[URL])
        self.assertEqual(worksheet(r)[0]["evidence"],QUOTE)
        self.assertEqual(r["results"][0]["commercial"]["priority"],"hold")

    def test_mechanical_checks_only(self):
        for path in ("about-us","clients/retail","event-hire","terms-conditions","news/updates"):
            self.assertEqual(public_url(ROOT+path),"pine.example")
        for url in ("http://pine.example","https://user@pine.example",ROOT+"checkout",
                    ROOT+"%61dmin",ROOT+"?token=secret","https://127.0.0.1/","https://x.internal/"):
            self.assertIsNone(public_url(url))

    def test_no_page_substitution_or_fabrication(self):
        for src in ([],[dict(url="https://ash.example/",quote=QUOTE)],
                    [dict(url=URL,quote="We have made this up.")]):
            f = Fetch({URL:"<p>"+BLOCK+"</p>"})
            r,e = drive(f,batch(dict(FIND,sources=src)))
            self.assertEqual(len(e),1)
            self.assertTrue(r["summary"]["incomplete"])
            self.assertFalse(worksheet(r))
            self.assertNotIn("https://ash.example/",f.calls)

    def test_no_assisted_promotion(self):
        r,_ = drive(None,batch(FIND),dict(url=URL,source="source1",blocks=[BLOCK]),REVIEW)
        self.assertEqual(r["results"][0]["status"],"needs_live_check")
        self.assertFalse(worksheet(r))

    def test_adjacent_owner_and_no_inferred_mailbox(self):
        buyer = dict(url=ROOT,name="Penny Jones",role="Owner",quote="Penny Jones Owner",email="")
        for email in ("","penny@pine.example"):
            f = Fetch({URL:"<p>"+BLOCK+"</p>",ROOT:"<h2>Penny Jones</h2><p>Owner</p>"})
            r,_ = drive(f,batch(FIND),dict(REVIEW,buyer=dict(buyer,email=email)))
            self.assertEqual(bool(r["results"][0]["leaders"]),not email)
            self.assertEqual(bool(worksheet(r)),not email)

    def test_hold_and_suppression(self):
        f = Fetch({URL:"<p>"+BLOCK+"</p>"})
        r,e = drive(f,batch(dict(FIND,url="https://held.example/"),FIND),dict(REVIEW,verdict="dismiss"))
        self.assertEqual(f.calls,[URL])
        self.assertEqual(r["summary"]["outcomes"],{"commercial_hold":1})
        self.assertFalse(worksheet(r))

    def test_access_block_and_budget(self):
        f = Fetch({URL:"robots_policy"})
        r,e = drive(f,batch(FIND))
        self.assertEqual(len(e),1)
        self.assertFalse(worksheet(r))
        r,e = drive(f,batch(*([FIND]*6)))
        self.assertTrue(r["summary"]["incomplete"])
        self.assertEqual(r["results"],[])

    def test_preserve_work_on_interruption(self):
        f = Fetch({URL:"<p>"+BLOCK+"</p>"})
        r,_ = drive(f,batch(FIND),REVIEW,ResearchUnavailable("quota"),rounds=2)
        self.assertEqual(len(r["results"]),1)
        self.assertEqual(r["summary"]["interruption"],"quota")

    @patch("vm1.hosted_research.subprocess.run")
    def test_reject_keyed_login(self,run):
        run.return_value = CompletedProcess([],0,"Logged in using API key","")
        with self.assertRaises(ResearchUnavailable):
            exchange("discover")
        self.assertEqual(run.call_count,1)

    @patch("vm1.hosted_research.subprocess.run")
    def test_hosted_adapter_contract(self,run):
        def fake(cmd,**kw):
            self.assertNotIn("OPENAI_API_KEY",kw["env"])
            if cmd[1]=="login":
                return CompletedProcess([],0,"","Logged in using ChatGPT")
            self.assertIn("read-only",cmd)
            self.assertIn("shell_tool",cmd)
            self.assertIn('web_search="live"',cmd)
            Path(cmd[cmd.index("-o")+1]).write_text(json.dumps(batch(FIND)))
            return CompletedProcess([],0)
        run.side_effect = fake
        self.assertEqual(exchange("discover"),batch(FIND))
