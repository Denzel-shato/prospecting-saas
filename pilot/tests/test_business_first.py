import unittest

from tests.test_live_research import Fetch, ROOT
from vm1.assisted_research import Session
from vm1.business_first import MARKETS, pool
from vm1.scope_review import worksheet

GAP="Every week we lose several hours matching incoming parcels to missing forms."
OTHER="https://ash.example/"
CASE=dict(verdict="investigate",reason="Matching work consumes hours.",cheaper_option="Include a printed reference.",
          question="How many parcels are unidentifiable each week?")


def session(*answers):
    events = []
    responses = iter(answers)
    def exchange(kind,**payload):
        events.append((kind,payload))
        return next(responses)
    return Session(exchange),events


def start(*answers):
    return session(dict(index=0),dict(results=[dict(url=ROOT,content=GAP)]),dict(indices=[0]),*answers)


class BusinessFirst(unittest.TestCase):
    def test_multi_operator_no_snippet_requirement(self):
        s,events=session(dict(index=0),dict(results=[dict(url=ROOT),dict(url=ROOT+"faq"),
            dict(url=OTHER,content=GAP),dict(url="https://hold.example/")]),
            dict(indices=[0,1]),dict(verdict="clear"),dict(index=1),dict(verdict="clear"))
        f=Fetch({url:"<p>Our workshop repairs lenses and cameras.</p>" for url in (ROOT,OTHER)})
        report=s.fixed_research({"hold.example"},1,2,2,f)
        self.assertEqual(f.calls,[ROOT,OTHER])
        self.assertEqual(events[1][1]["query"],MARKETS[0])
        self.assertEqual(report["summary"]["outcomes"],{"no_evidence":2})
        self.assertNotIn(GAP,str(report))
        self.assertEqual(report["history"][0]["eligible_domains"],2)

    def test_market_cannot_be_rewritten(self):
        s,_=session(dict(index=0),dict(phrase="manual order errors",results=[]))
        with self.assertRaises(ValueError):
            s.fixed_research(set(),1,1,1)

    def test_disallowed_sources_and_bad_indices(self):
        self.assertFalse(pool([dict(url=u) for u in ["http://pine.example","https://reddit.com/",
            ROOT+"login",ROOT+"contact",ROOT+"?q=test",ROOT+"#link","https://user@pine.example/"]],set()))
        for index in (True,-1,50):
            s,_=start(dict(verdict="gap",index=index))
            r=s.fixed_research(set(),1,1,1,Fetch({ROOT:"<p>"+GAP+"</p>"}))
            self.assertTrue(r["summary"]["incomplete"])

    def test_counter_before_contacts(self):
        s,events=start(dict(verdict="gap",index=0),dict(index=0),dict(verdict="counter",index=0))
        f=Fetch({ROOT:'<p>'+GAP+'</p><a href="/contact">Contact</a><a href="/faq">FAQ</a>',
                 ROOT+"faq":"<p>Our new parcel matching process has resolved this issue.</p>"})
        r=s.fixed_research(set(),1,1,3,f)
        self.assertEqual(f.calls,[ROOT,ROOT+"faq"])
        self.assertEqual(r["results"][0]["status"],"counterevidence")
        self.assertNotIn("challenge",[a for a,b in events])

    def test_buyer_after_challenge_only(self):
        for result in ("dismiss","investigate"):
            answers=[dict(verdict="gap",index=0),dict(CASE,verdict=result),dict(index=0)]
            s,events=start(*answers)
            f=Fetch({ROOT:'<p>'+GAP+'</p><a href="/about">About</a><a href="https://ash.example/contact">Other</a>',
                     ROOT+"about":"<p>Our business began in the 1980s.</p>"})
            r=s.fixed_research(set(),1,1,2,f)
            self.assertEqual(f.calls,[ROOT,ROOT+"about"] if result=="investigate" else [ROOT])
            self.assertEqual(len(worksheet(r)),int(result=="investigate"))
            self.assertEqual(r["results"][0]["commercial"]["priority"],"hold")
            self.assertEqual(r["results"][0]["source"]["excerpt"],GAP)
            self.assertNotIn("recipient",r["results"][0])

    def test_assisted_and_access_denied(self):
        s,_=start(dict(url=ROOT,source="capture",blocks=[GAP]),dict(verdict="gap",index=0),CASE)
        r=s.fixed_research(set(),1,1,1)
        self.assertFalse(worksheet(r))
        self.assertEqual(r["results"][0]["status"],"needs_live_check")
        s,_=start()
        f=Fetch({ROOT:"robots_policy"})
        self.assertEqual(s.fixed_research(set(),1,1,3,f)["results"][0]["status"],"access_hold")
        self.assertEqual(f.calls,[ROOT])

    def test_hypothetical_and_temporary(self):
        for phrase in ("If orders arrive late we may lose time.","We temporarily stopped taking orders."):
            s,_=start(dict(verdict="gap",index=0))
            f=Fetch({ROOT:"<p>"+phrase+"</p>"})
            self.assertEqual(s.fixed_research(set(),1,1,1,f)["results"][0]["status"],"counterevidence")

    def test_actual_incident_followed_by_conditional_instructions(self):
        message = "We have seen orders arrive without a packing list, if you forget please call."
        s,_ = start(dict(verdict="gap",index=0),dict(CASE,verdict="uncertain"))
        f = Fetch({ROOT:"<p>"+message+"</p>"})
        row = s.fixed_research(set(),1,1,1,f)["results"][0]
        self.assertEqual(row["source"]["excerpt"],message)
        self.assertEqual(row["status"],"commercial_hold")

    def test_bad_shortlist_never_opens_a_page(self):
        for indices in ([0,0],[1],[False],None):
            s,_ = session(dict(index=0),dict(results=[dict(url=ROOT)]),dict(indices=indices))
            f = Fetch({})
            report = s.fixed_research(set(),1,1,1,f)
            self.assertTrue(report["summary"]["incomplete"])
            self.assertEqual(f.calls,[])
