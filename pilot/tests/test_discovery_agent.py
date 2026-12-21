import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

from scripts.discovery_agent import Sources,Researcher,run,ResearchUnavailable,CAP,memory,metrics
from tests.test_gemini_exa import gem,ROOT

# Neutral passage exercises an explicit read independently of automatic excerpts.
QUOTE = "Each Friday the team checks missing artwork approvals by hand."


def decision(action,finds=None):
    return gem(dict(action=action,query="order delays",ids=[1],note="check",finds=finds or []))


def audit(**changes):
    row = dict(id=1,actor="operator",state="recurring",impact="observed",
               workflow="addressable",reason="budget unknown")
    row.update(changes)
    return gem(dict(rows=[row]))


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root=Path(folder.name)
        (root/"phase2").mkdir()
        self.path=root/"phase2"/"report.json"
        self.exa=Sources(root,"","",Mock(return_value=dict(
            costDollars={"total":0.004},results=[dict(url=ROOT,text="X"*4500+QUOTE,highlights=["approvals"])])))
        self.model=Researcher(root/"phase2","","",Mock())
        self.r=dict(start=0,limit=1,history=[],queries=[],pages=[],expand=[],done=False,candidates=[])
        self.find=dict(id=1,source_kind="own",company_id=1,identity_quote="",name="Pine",quote=QUOTE,harm="lost time",opportunity="tracking",caveat="unknown size")

    def test_expand_and_bind(self):
        self.model.send.side_effect=[decision("search"),decision("read"),decision("finish",[
            dict(self.find,quote=QUOTE+" invented"),dict(self.find,id=0),self.find,self.find]),audit()]
        result=run(self.model,self.exa,self.path,self.r)
        self.assertEqual([x["url"] for x in result["candidates"]],[ROOT])
        self.assertEqual(len(result["history"][-1]["errors"]),3)
        inputs=[c.args[2]["input"] for c in self.model.send.call_args_list]
        self.assertIn("approvals",inputs[1])
        self.assertNotIn(QUOTE,inputs[1])
        self.assertIn(QUOTE,inputs[2])

    def test_resume_after_interruption(self):
        self.model.send.side_effect=[decision("search"),ResearchUnavailable("quota")]
        with self.assertRaises(ResearchUnavailable):
            run(self.model,self.exa,self.path,self.r)
        self.model.send.side_effect=[decision("search"),decision("finish")]
        result=run(self.model,self.exa,self.path,json.loads(self.path.read_text()))
        self.assertTrue(result["done"])
        self.exa.send.assert_called_once()

    @patch("scripts.field_trial.time.sleep")
    def test_retry_cannot_exceed_cap(self,sleep):
        self.model.log=[dict(provider="gemini") for _ in range(CAP-2)]
        self.model.send.side_effect=ResearchUnavailable("gemini HTTP 503.")
        with self.assertRaisesRegex(ResearchUnavailable,"503"):
            run(self.model,self.exa,self.path,self.r)
        self.assertEqual(self.model.send.call_count,2)
        self.exa.send.assert_not_called()

    def test_exclusions(self):
        self.exa.excluded.add("pine.example")
        self.model.send.side_effect=[decision("search"),decision("finish",[self.find])]
        self.assertFalse(run(self.model,self.exa,self.path,self.r)["candidates"])

    @patch("scripts.field_trial.time.sleep")
    def test_retry_cannot_strand_paid_search(self,sleep):
        for remaining in (2,3):
            self.model.log=[dict(provider="gemini") for _ in range(CAP-remaining)]
            self.model.send.side_effect=[ResearchUnavailable("gemini HTTP 503."),decision("search")]
            r=dict(self.r,history=[],done=False,review=False)
            self.assertTrue(run(self.model,self.exa,self.path,r)["done"])
            self.assertEqual(self.model.count("gemini"),CAP-remaining+2)
            self.exa.send.assert_not_called()

    def test_no_duplicate_reads(self):
        self.model.send.side_effect=[decision("search")]+[decision("read")]*3
        r=run(self.model,self.exa,self.path,self.r)
        self.assertEqual(sum(QUOTE in c.args[2]["input"] for c in self.model.send.call_args_list),1)
        self.assertTrue(r["history"][-1]["exhausted"])

    def test_adaptive_second_search(self):
        self.r["limit"]=2
        second=decision("search")
        part=second["steps"][0]["content"][0]
        part["text"]=part["text"].replace("order delays","unmatched artwork approvals")
        self.model.send.side_effect=[decision("search"),second,decision("finish")]
        r=run(self.model,self.exa,self.path,self.r)
        self.assertEqual(len(r["queries"]),2)
        self.assertEqual(len(r["pages"]),1)
        self.assertIn("approvals",self.model.send.call_args_list[1].args[2]["input"])

    def test_uncertain_actor_and_other_disqualifiers_fail_closed(self):
        from scripts.discovery_agent import challenge
        for reply in (audit(actor="customer"),audit(state="hypothetical"),audit(state="resolved"),
                      audit(impact="unsupported"),audit(workflow="physical"),gem(dict(rows=[]))):
            fake=Mock()
            fake.call.return_value=json.loads(reply["steps"][0]["content"][0]["text"])
            r=dict(pages=[dict(id=1,text=QUOTE,url=ROOT,title="Test")],candidates=[],holds=[],
                   proposals=[dict(self.find,opportunity="PRIVATE_HYPOTHESIS")])
            challenge(fake,r)
            self.assertNotIn("PRIVATE_HYPOTHESIS",fake.call.call_args.args[1]["input"])
            self.assertFalse(r["candidates"])
            self.assertEqual(len(r["holds"]),1)

    def test_highlight_alone_is_not_evidence(self):
        self.exa.send.return_value["results"][0].update(text="unrelated",highlights=[QUOTE])
        self.model.send.side_effect=[decision("search"),decision("finish",[self.find])]
        r=run(self.model,self.exa,self.path,self.r)
        self.assertFalse(r["candidates"])
        self.assertIn("Quote mismatch",r["history"][-1]["errors"][0])

    def test_review_resume_without_search_replay(self):
        self.model.send.side_effect=[decision("search"),decision("read"),decision("finish",[self.find]),
                                     ResearchUnavailable("quota")]
        with self.assertRaises(ResearchUnavailable):
            run(self.model,self.exa,self.path,self.r)
        r=json.loads(self.path.read_text())
        self.assertEqual(r["candidates"],[])
        self.model.send.side_effect=[audit(impact="quantified")]
        result=run(self.model,self.exa,self.path,r)
        self.assertEqual(result["candidates"][0]["grade"],"A")
        self.exa.send.assert_called_once()
        self.assertIsNone(metrics(result)["precision"])
        result["candidates"][0]["status"]="accepted"
        self.assertEqual(metrics(result)["precision"],1)

    def test_previous_feedback_and_domains(self):
        old=self.path.parent/"discovery-agent-v2-old.json"
        old.write_text(json.dumps(dict(queries=["fresh order"],candidates=[
            dict(domain="pine.example",status="rejected",feedback="customer problem")])))
        lessons,queries=memory(self.path.parent,self.path,dict(results=[dict(domain="old.example")]),self.exa)
        self.assertEqual(queries,["fresh order"])
        self.assertEqual(lessons[-1]["feedback"],"customer problem")
        self.assertEqual(self.exa.reviewed,{"pine.example","old.example"})

    def test_requests_39_through_43_recover_without_exa(self):
        self.r.update(start=38,limit=2,queries=["first","second"],
                      pages=[dict(id=1,url=ROOT,title="Operator",text=QUOTE,highlights=[])])
        self.model.log=[dict(provider="gemini")]*43
        self.exa.log=[dict(provider="exa")]*24
        self.model.send.return_value=decision("finish",[self.find])
        r=run(self.model,self.exa,self.path,self.r)
        self.assertTrue(r["done"])
        self.assertEqual(r["candidates"],[])
        self.assertEqual(r["holds"][0]["status"],"needs_evidence_review")
        self.assertEqual(self.model.count("gemini"),44)
        self.exa.send.assert_not_called()

    @patch("scripts.field_trial.time.sleep")
    def test_503_does_not_retry_through_reserved_slot(self,sleep):
        self.r.update(queries=["first"],pages=[dict(id=1,url=ROOT,title="Operator",text=QUOTE,highlights=[])])
        self.model.log=[dict(provider="gemini") for _ in range(CAP-2)]
        self.model.send.side_effect=ResearchUnavailable("gemini HTTP 503.")
        with self.assertRaisesRegex(ResearchUnavailable,"503"):
            run(self.model,self.exa,self.path,self.r)
        self.model.send.assert_called_once()
        sleep.assert_not_called()
        self.exa.send.assert_not_called()

    def test_offline_inspection_matches_actual_cache_and_excludes_private_state(self):
        from scripts.discovery_agent import inspect_saved
        self.exa.collect("first",[])
        self.r.update(queries=["first","missing"],memory=["private note"])
        self.path.write_text(json.dumps(self.r))
        with patch("scripts.discovery_agent.Sources",side_effect=AssertionError),patch(
                "scripts.discovery_agent.Researcher",side_effect=AssertionError):
            dest=inspect_saved(self.exa.root,self.path)
        data=json.loads(dest.read_text())
        self.assertNotIn("private note",dest.read_text())
        self.assertEqual([s["cache_present"] for s in data["searches"]],[True,False])
        self.assertEqual(data["sources"][0]["url"],ROOT)
        self.assertIn(QUOTE,data["sources"][0]["text"])

    def test_deep_interview_unknown_operator_never_assigned_to_publisher(self):
        quote="Our team loses hours every week fixing failed inventory transfers."
        self.exa.send.return_value["results"]=[dict(url=ROOT,title="Founder interview",
                                                  text="Opening remarks. "*1500+quote)]
        self.model.send.side_effect=[decision("search"),decision("finish",[dict(self.find,quote=quote)])]
        r=run(self.model,self.exa,self.path,self.r)
        self.assertIn(quote,self.model.send.call_args.args[2]["input"])
        self.assertEqual(r["candidates"],[])
        self.assertEqual(r["holds"][0]["status"],"identity_unresolved")
        self.assertIsNone(r["holds"][0]["domain"])

    def test_interview_requires_independent_operator_page_and_matching_actor(self):
        identity="I am the founder of Ash Workshop."
        self.exa.send.return_value["results"]=[
            dict(url=ROOT,title="Podcast",text=identity+" "+QUOTE),
            dict(url="https://ash.example/",title="Ash Workshop",text="Our company")]
        item=dict(self.find,name="Ash Workshop",source_kind="interview",company_id=2,identity_quote=identity)
        self.model.send.side_effect=[decision("search"),decision("finish",[item]),audit(actor="interviewee")]
        r=run(self.model,self.exa,self.path,self.r)
        self.assertEqual(r["candidates"][0]["domain"],"ash.example")
        self.assertEqual(r["candidates"][0]["url"],ROOT)

    def test_query_pivot(self):
        from scripts.discovery_agent import same_angle
        self.assertTrue(same_angle('"currently taking us" "quotes"','"quoting process" "lead time"'))
        self.assertFalse(same_angle('"production backlog" "shipping"','"quoting process" "lead time"'))

    def test_replay_uses_existing_pages_and_no_exa(self):
        self.r.update(limit=0,replay=True,queries=["old"],pages=[
            dict(id=1,url=ROOT,title="Operator",text=QUOTE,highlights=[])])
        self.model.send.side_effect=[decision("search"),decision("finish",[self.find]),audit()]
        r=run(self.model,self.exa,self.path,self.r)
        self.assertEqual(len(r["candidates"]),1)
        self.exa.send.assert_not_called()
        self.assertEqual(self.model.count("gemini"),3)

    def test_focus_jumps_to_literal_phrase(self):
        self.exa.send.return_value["results"][0]["text"]="Introduction. "*2300+QUOTE
        read=decision("read")
        part=read["steps"][0]["content"][0]
        part["text"]=json.dumps(dict(json.loads(part["text"]),focus="artwork approvals"))
        self.model.send.side_effect=[decision("search"),read,decision("finish",[self.find]),audit()]
        r=run(self.model,self.exa,self.path,self.r)
        self.assertTrue(r["candidates"])
        self.assertGreater(r["offsets"]["1"],20000)
