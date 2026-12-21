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


class ResolutionTests(unittest.TestCase):
    def setUp(self):
        from datetime import date
        self.today=date(2026,12,21)
        self.speaker="Jane Rivera"
        self.turn=self.speaker+": "+QUOTE
        self.src=dict(url=ROOT,quote=QUOTE,opening=self.speaker,context=self.turn,ending="",date="2025-02-15")
        self.bio="Jane Rivera is president of Cedar Works."
        self.update="We still lose two days every week to missing artwork approvals."
        self.pages=[dict(id=1,url="https://cedar.example/",text=self.bio),
                    dict(id=2,url="https://cedar.example/news",text="October 5, 2026 "+self.update)]
        self.answer=dict(company="Cedar Works",affiliation=1,bio=self.bio,attribution=self.turn,
                         update=2,quote=self.update,date_text="October 5, 2026",date_iso="2026-10-05",
                         state="ongoing",reason="Recurring delay")

    def test_auto_resolve_uses_selected_source_and_preserves_evidence_checks(self):
        from scripts.discovery_agent import transcript
        source=dict(self.src,id=15,title="Interview",text=self.turn)
        hold=dict(id=15,url=ROOT,quote=QUOTE,status="identity_unresolved")
        report=dict(pages=[source],holds=[hold])
        self.assertEqual(transcript(report,0),transcript(report,15))
        for change in (dict(id=16),dict(url="https://other.example/"),dict(quote="fabricated")):
            with self.assertRaises(ResearchUnavailable):
                transcript(dict(report,holds=[dict(hold,**change)]),0)
        report["holds"].append(dict(hold,id=16))
        with self.assertRaises(ResearchUnavailable):
            transcript(report,0)
        self.assertEqual(transcript(report,15)["quote"],QUOTE)

    def verdict(self,**changes):
        from scripts.discovery_agent import resolution_verdict
        return resolution_verdict(self.src,self.speaker,self.pages,dict(self.answer,**changes),self.today)

    def test_attributed_and_current_can_only_enter_manual_review(self):
        self.assertEqual(self.verdict()["status"],"manual_review")
        self.assertEqual(self.verdict(state="resolved")["status"],"resolved")
        self.assertIsNone(self.verdict(state="unclear")["domain"])

    def test_roster_or_similar_story_is_not_speaker_proof(self):
        self.src["context"]="Introducing Jane Rivera and a guest. "+QUOTE
        result=self.verdict(attribution=self.src["context"])
        self.assertFalse(result["speaker_confirmed"])
        self.assertEqual(result["status"],"identity_unresolved")
        self.assertIsNone(result["domain"])
        self.assertIn("affiliation",result)

    def test_fabricated_cross_domain_stale_or_future_proof_is_held(self):
        for change in [dict(bio="Jane Rivera is Cedar Works CEO"),dict(quote="invented"),
                       dict(date_iso="2026-11-01"),dict(affiliation=True)]:
            self.assertIsNone(self.verdict(**change)["domain"])
        self.pages[1]["url"]="https://unrelated.example/"
        self.assertIsNone(self.verdict()["domain"])
        self.pages[1]["url"]="https://cedar.example/news"
        for stamp in ("2025-01-10","2027-01-10"):
            self.pages[1]["text"]=stamp+" "+self.update
            self.assertIsNone(self.verdict(date_text=stamp,date_iso=stamp)["domain"])

    def test_resolver_uses_bounded_public_links_and_no_search(self):
        from scripts.discovery_agent import resolve
        from tests.test_live_research import Fetch
        fetch=Fetch({"https://cedar.example/":"<p>"+self.bio+'</p><a href="/news">News</a>',
                     "https://cedar.example/news":"<p>October 5, 2026 "+self.update+"</p>"})
        state=dict(start=0,attempted=[],pages=[],links={},seeds=[])
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)
            send=Mock(side_effect=[gem(dict(speaker=self.speaker,mention=self.speaker,
                    sites=[ROOT,"https://cedar.example/fake"])),gem(dict(links=[1])),gem(self.answer)])
            model=Researcher(path,"mock","",send)
            result=resolve(model,fetch,self.src,path/"case.json",state,set(),self.today)
        self.assertEqual(result["status"],"manual_review")
        self.assertEqual(fetch.calls,[p["url"] for p in self.pages])
        self.assertEqual([c.args[0] for c in send.call_args_list],["gemini"]*3)

    def test_unlabelled_admission_stops_before_prompt_or_network(self):
        from scripts.discovery_agent import resolve_cli
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            path=root/"pilot.json"
            text="[01:24] Introducing Jane Rivera.\n[20:52] "+QUOTE
            path.write_text(json.dumps(dict(
                pages=[dict(id=15,url=ROOT,title="Podcast",text=text)],
                holds=[dict(id=15,url=ROOT,status="identity_unresolved",quote=QUOTE)])))
            model=Researcher(root,"","",Mock())
            model.log=[dict(provider="gemini")]*47
            args=SimpleNamespace(resolve=15,seed=[],live=True)
            with patch("builtins.input",side_effect=AssertionError),patch(
                    "scripts.discovery_agent.getpass",side_effect=AssertionError):
                resolve_cli(args,root,path,model,set())
            model.send.assert_not_called()

    @patch("scripts.field_trial.time.sleep")
    def test_lookup_503_preserves_two_remaining_attempts(self,sleep):
        from scripts.discovery_agent import resolve
        state=dict(start=45,attempted=[],pages=[],links={},seeds=[])
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            model=Researcher(root,"mock","",Mock(side_effect=ResearchUnavailable("gemini HTTP 503.")))
            model.log=[dict(provider="gemini")]*45
            with self.assertRaisesRegex(ResearchUnavailable,"Speaker lookup"):
                resolve(model,Mock(),self.src,root/"case.json",state,set(),self.today)
            self.assertEqual(model.count("gemini"),46)
            sleep.assert_not_called()

    def test_one_attempt_is_only_used_to_review_grounded_evidence(self):
        from scripts.discovery_agent import resolve
        from tests.test_live_research import Fetch
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            state=dict(start=45,attempted=[],pages=[],links={},seeds=[])
            model=Researcher(root,"mock","",Mock(return_value=gem(self.answer)))
            model.log=[dict(provider="gemini")]*47
            fetch=Fetch({p["url"]:"<p>"+p["text"]+"</p>" for p in self.pages})
            with self.assertRaisesRegex(ResearchUnavailable,"reserved"):
                resolve(model,fetch,self.src,root/"case.json",state,set(),self.today)
            model.send.assert_not_called()
            state["seeds"]=[p["url"] for p in self.pages]
            result=resolve(model,fetch,self.src,root/"case.json",state,set(),self.today)
            self.assertEqual(result["status"],"manual_review")
            self.assertEqual(model.count("gemini"),48)
            model.send.assert_called_once()

    def test_unlabelled_official_transcript_requires_same_words_and_name(self):
        self.src["context"]="A guest speaks. "+QUOTE
        self.pages.append(dict(id=3,url="https://cedar.example/transcript",text="Other Person: "+QUOTE))
        self.assertFalse(self.verdict()["speaker_confirmed"])
        self.pages[-1]["text"]=self.turn
        self.assertTrue(self.verdict()["speaker_confirmed"])

    def test_unlabelled_uses_remaining_attempt_for_independent_evidence(self):
        from scripts.discovery_agent import resolve
        from tests.test_live_research import Fetch
        self.src["context"]="Someone said "+QUOTE
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            state=dict(start=45,attempted=[],pages=[],links={},corroborate=True,
                       seeds=[p["url"] for p in self.pages])
            reply=dict(self.answer,person=self.speaker,attribution="",standalone="yes")
            model=Researcher(root,"mock","",Mock(return_value=gem(reply)))
            model.log=[dict(provider="gemini")]*47
            fetch=Fetch({p["url"]:"<p>"+p["text"]+"</p>" for p in self.pages})
            result=resolve(model,fetch,self.src,root/"case.json",state,set(),self.today)
            self.assertEqual(result["status"],"independent_evidence_review")
            self.assertEqual(result["review_quote"],self.update)
            self.assertFalse(result["speaker_confirmed"])
            self.assertEqual(model.count("gemini"),48)

    def test_no_shared_name_no_review_charge(self):
        from scripts.discovery_agent import resolve
        from tests.test_live_research import Fetch
        self.src["context"]=QUOTE
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            state=dict(start=0,attempted=[],pages=[],links={},corroborate=True,seeds=["https://cedar.example/"])
            model=Researcher(root,"mock","",Mock())
            result=resolve(model,Fetch({"https://cedar.example/":"<p>Other Company</p>"}),
                           self.src,root/"case.json",state,set(),self.today)
            self.assertEqual(result["status"],"identity_unresolved")
            model.send.assert_not_called()


class AutonomousDiscoveryTests(unittest.TestCase):
    def setUp(self):
        from scripts import discovery_agent as agent
        from scripts.gemini_exa import Trial
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.phase=self.root/"phase2"
        self.phase.mkdir()
        self.agent=agent
        self.report=self.phase/"autonomous/report.json"
        agent.save(self.root/"report.json",dict(results=[dict(domain="past.example")],usage=dict(exa_attempts=24)))
        agent.save(self.root/"usage.json",[dict(provider="exa",cost="0.004",digest=str(i)) for i in range(24)])
        agent.save(self.phase/"usage.json",[dict(provider="gemini") for _ in range(47)])
        self.send=Mock()
        self.send_init=Trial.__init__
        self.first="operators describe lost paperwork"
        self.next="manufacturers correcting duplicate orders"
        self.find=dict(id=2,source_kind="own",company_id=2,identity_quote="",name="Pine",
                       quote=QUOTE,harm="lost time",opportunity="routing",caveat="volume unknown")

    def step(self,action="finish",query="",finds=None,discard=None):
        return gem(dict(action=action,query=query,objective="First person recurring costs",
                        assessment="merchant feedback",change="try a different source",
                        finds=finds or [],discard=discard or [],reads=[]))

    def hits(self,url):
        return dict(results=[dict(url=url,text=QUOTE,title="Operations"),
                             dict(url="https://past.example/",text=QUOTE)],costDollars={"total":0.004})

    def cli(self,mode="--live",answer="YES",extra=()):
        a=self.agent
        def init(client,*args,**kwargs):
            self.send_init(client,*args,send=self.send,**kwargs)
        with patch.object(a,"ROOT",self.root),patch.object(a.Trial,"__init__",init),\
             patch("sys.argv",["pilot","--discover",mode,*extra]),patch.object(a.sys.stdin,"isatty",return_value=True),\
             patch("builtins.input",return_value=answer),patch.object(a,"getpass",side_effect=["gem-secret","exa-secret"]),\
             patch.object(a,"challenge",side_effect=AssertionError),patch.object(a,"resolve",side_effect=AssertionError):
            a.main()

    def test_from_blank_to_pivot_and_manual_decision(self):
        ledger=(self.root/"usage.json").read_bytes()
        self.send.side_effect=[self.step("search",self.first),self.hits("https://vendor.example/"),
                               self.step("search",self.next,discard=[1]),self.hits(ROOT),
                               self.step(finds=[self.find,dict(self.find,quote="wrong"),self.find])]
        self.cli()
        calls=self.send.call_args_list
        self.assertEqual([c.args[0] for c in calls],["gemini","exa","gemini","exa","gemini"])
        self.assertEqual(json.loads(calls[0].args[2]["input"].split("DATA\n")[-1])["sources"],[])
        self.assertEqual(calls[1].args[2]["query"],self.first)
        self.assertEqual(calls[3].args[2]["query"],self.next)
        self.assertIn("First person",calls[1].args[2]["objective"])
        self.assertEqual(calls[3].args[2]["excludeDomains"],["vendor.example","past.example"])
        self.assertNotIn("past.example",calls[2].args[2]["input"])
        data=json.loads(self.report.read_text())
        self.assertEqual(len(data["pages"]),2)
        self.assertEqual(len(data["candidates"]),1)
        self.assertIsNone(data["metrics"]["precision"])
        self.assertNotIn("-secret",self.report.read_text())
        self.cli("--review","a")
        self.assertEqual(json.loads(self.report.read_text())["metrics"]["precision"],1)
        self.assertEqual((self.root/"usage.json").read_bytes(),ledger)
        self.assertEqual(self.send.call_count,5)

    def test_no_authorization_no_call(self):
        self.cli(answer="NO")
        self.send.assert_not_called()

    def test_resume_never_repeats_search(self):
        self.send.side_effect=[self.step("search",self.first),self.hits(ROOT),ResearchUnavailable("gemini HTTP 429.")]
        with self.assertRaises(ResearchUnavailable):
            self.cli()
        self.send.side_effect=[self.step(finds=[dict(self.find,id=1,company_id=1)])]
        self.cli()
        self.assertEqual(sum(c.args[0]=="exa" for c in self.send.call_args_list),1)
        self.assertEqual(len(json.loads(self.report.read_text())["candidates"]),1)

    def test_no_retry_of_uncertain_charge(self):
        self.send.side_effect=[self.step("search",self.first),ResearchUnavailable("exa timeout.")]
        with self.assertRaises(ResearchUnavailable):
            self.cli()
        with self.assertRaisesRegex(ResearchUnavailable,"charges"):
            self.cli()
        self.assertEqual(self.send.call_count,2)

    def test_search_ceiling_even_if_model_keeps_asking(self):
        replies=[]
        for i in range(4):
            replies.extend([self.step("search","market "+str(i)),self.hits(ROOT)])
        self.send.side_effect=replies+[self.step("search","extra search")]*4
        self.cli()
        data=json.loads(self.report.read_text())
        self.assertEqual(data["usage"]["exa"],4)
        self.assertEqual(data["usage"]["gemini"],4)

    def test_saved_empty_finish_reopens_only_after_approval(self):
        self.send.side_effect=[self.step("search",self.first),self.hits("https://vendor.example/"),
                               ResearchUnavailable("gemini HTTP 429.")]
        with self.assertRaises(ResearchUnavailable):
            self.cli()
        old=json.loads(self.report.read_text())
        old.update(done=True,batch=[],discarded=[1])
        old["history"].append(dict(action="finish",assessment="only vendors"))
        self.agent.save(self.report,old)
        self.cli(answer="NO")
        self.assertEqual(json.loads(self.report.read_text()),old)
        self.assertEqual(self.send.call_count,3)
        self.send.side_effect=[self.step("search",self.next),self.hits(ROOT),self.step(finds=[self.find])]
        self.cli()
        plan=json.loads(self.send.call_args_list[3].args[2]["input"].split("DATA\n")[-1])
        self.assertEqual(plan["allowed_actions"],["search"])
        self.assertEqual(plan["history"][-1]["assessment"],"only vendors")
        self.assertEqual(plan["searches_left"],3)
        data=json.loads(self.report.read_text())
        self.assertEqual(data["queries"],[self.first,self.next])
        self.assertEqual(data["usage"]["exa"],2)
        self.assertEqual(data["usage"]["gemini"],4)
        self.assertEqual(len(data["candidates"]),1)
        self.cli()
        self.assertEqual(self.send.call_count,6)

    def test_empty_finish_pivots_without_replaying_source_text(self):
        self.send.side_effect=[self.step("search",self.first),self.hits("https://vendor.example/"),
                               self.step(discard=[1]),self.step("search",self.next),
                               self.hits(ROOT),self.step(finds=[self.find])]
        self.cli()
        self.assertNotIn(QUOTE,self.send.call_args_list[3].args[2]["input"])
        data=json.loads(self.report.read_text())
        self.assertEqual(data["queries"],[self.first,self.next])
        self.assertTrue(data["done"])
        self.assertEqual(len(data["candidates"]),1)

    def test_empty_finish_cannot_reset_gemini_cap(self):
        self.send.side_effect=[self.step("search",self.first),self.hits(ROOT)]+[self.step()]*7
        self.cli()
        self.cli()
        self.assertEqual(self.send.call_count,8)
        self.assertEqual(json.loads(self.report.read_text())["usage"]["gemini"],7)

    def test_request_54_failed_planning_recovery(self):
        self.send.side_effect=[self.step("search",self.first),self.hits("https://vendor.example/"),
                               ResearchUnavailable("gemini HTTP 429.")]
        with self.assertRaises(ResearchUnavailable):
            self.cli()
        data=json.loads(self.report.read_text())
        data.update(batch=[],discarded=[1])
        data["history"].append(dict(action="finish",assessment="vendors"))
        self.agent.save(self.report,data)
        ledger=self.phase/"usage.json"
        self.agent.save(ledger,json.loads(ledger.read_text())+[dict(provider="gemini")]*5)
        self.cli(answer="NO")
        self.assertEqual(json.loads(self.report.read_text()),data)
        self.assertEqual(self.send.call_count,3)
        self.send.side_effect=[self.step("search",self.next),self.hits(ROOT),self.step(finds=[self.find])]
        self.cli()
        req=self.send.call_args_list[3].args[2]
        self.assertEqual(req["model"],"gemini-3.5-flash-lite")
        plan=json.loads(req["input"].split("DATA\n")[-1])
        self.assertEqual((plan["turns_left"],plan["searches_left"]),(6,3))
        data=json.loads(self.report.read_text())
        self.assertEqual(data["recovery_limit"],60)
        self.assertEqual(data["queries"],[self.first,self.next])
        self.assertEqual(data["usage"]["exa"],2)
        self.assertEqual(len(data["candidates"]),1)

    def plan(self,index):
        return json.loads(self.send.call_args_list[index].args[2]["input"].split("DATA\n")[-1])

    def test_lead_is_preserved_but_never_promoted_or_excluded(self):
        lead=self.step("search",self.next,discard=[1])
        part=lead["steps"][0]["content"][0]
        part["text"]=json.dumps(dict(json.loads(part["text"]),leads=[
            dict(id=1,quote=QUOTE,signal="weekly checks",missing="cost"),
            dict(id=1,quote=QUOTE+" invented",signal="x",missing="y")]))
        self.send.side_effect=[self.step("search",self.first),self.hits(ROOT),lead,
                               self.hits("https://other.example/")]+[self.step()]*6
        self.cli()
        data=json.loads(self.report.read_text())
        self.assertEqual([x["status"] for x in data["leads"]],["needs_investigation"])
        self.assertEqual(data["candidates"],[])
        self.assertEqual(data["discarded"],[])
        self.assertIn("Lead quote not found",data["history"][1]["errors"][0])
        self.assertNotIn("pine.example",self.send.call_args_list[3].args[2]["excludeDomains"])

    def test_imagined_sentence_is_rejected_before_exa_is_charged(self):
        self.send.side_effect=[self.step("search","We are losing hours every week to manual entry"),
                               self.step("search",self.first),self.hits(ROOT),self.step(finds=[dict(self.find,id=1,company_id=1)])]
        self.cli()
        self.assertEqual([c.args[0] for c in self.send.call_args_list],["gemini","gemini","exa","gemini"])
        self.assertIn("imagined",self.plan(1)["history"][0]["errors"][0])

    def test_query_guard_allows_places_and_descriptions(self):
        check=self.agent.IMAGINED.search
        for q in ("Service notices from US parts distributors after a system change",
                  "Member updates from a cooperative in Portland, OR about billing errors 2026"):
            self.assertFalse(check(q),q)
        for q in ("our team keeps retyping orders",'"orders keep getting lost" distributor',
                  "delays OR backlog notices","I spend every Friday fixing invoices"):
            self.assertTrue(check(q),q)

    def test_empty_run_is_not_offered_finish_and_sees_search_outcomes(self):
        self.send.side_effect=[self.step("search",self.first),self.hits("https://vendor.example/"),
                               self.step("search",self.next,discard=[1]),self.hits(ROOT),
                               self.step(finds=[self.find])]
        self.cli()
        second=self.plan(2)
        self.assertEqual(second["allowed_actions"],["search","read"])
        self.assertEqual(second["search_results"][0]["domains"],["vendor.example"])
        self.assertEqual(self.plan(4)["search_results"][0]["discarded"],1)

    def test_legacy_pending_search_resumes_with_an_identical_request(self):
        self.send.side_effect=[self.step("search",self.first),ResearchUnavailable("exa timeout.")]
        with self.assertRaises(ResearchUnavailable):
            self.cli()
        data=json.loads(self.report.read_text())
        data.pop("leads")
        data["pending"]=dict(query=self.first,objective="old objective",exclude=[])
        body=dict(query=self.first,type="lite",numResults=10,contents=dict(text=True,highlights=True),
                  objective="old objective")
        folder=self.report.parent
        self.agent.save(folder/("exa-"+self.agent.digest(body)+".json"),self.hits(ROOT))
        self.agent.save(folder/"usage.json",[dict(provider="exa",cost="0.004",digest=self.agent.digest(body))])
        self.agent.save(self.report,data)
        self.send.reset_mock()
        self.send.side_effect=[self.step(finds=[dict(self.find,id=1,company_id=1)])]
        self.cli()
        self.assertEqual([c.args[0] for c in self.send.call_args_list],["gemini"])
        self.assertEqual(len(json.loads(self.report.read_text())["candidates"]),1)

    def reply(self,**extra):
        value=self.step(extra.pop("action","finish"),extra.pop("query",""),extra.pop("finds",None))
        part=value["steps"][0]["content"][0]
        part["text"]=json.dumps(dict(json.loads(part["text"]),**extra))
        return value

    def test_model_chosen_date_window_reaches_exa(self):
        from datetime import date,timedelta
        self.send.side_effect=[self.reply(action="search",query=self.first,since_days=90),
                               self.hits(ROOT),self.step(finds=[dict(self.find,id=1,company_id=1)])]
        self.cli()
        since=(date.today()-timedelta(days=90)).isoformat()+"T00:00:00.000Z"
        self.assertEqual(self.send.call_args_list[1].args[2]["startPublishedDate"],since)
        self.assertEqual(self.plan(0)["today"],date.today().isoformat())
        self.assertEqual(self.plan(2)["search_results"][0]["published_since"],since)

    def test_no_or_invalid_window_adds_no_date_filter(self):
        for days in (0,-5,99999,"30",True):
            with self.subTest(days=days):
                self.setUp()
                self.send.side_effect=[self.reply(action="search",query=self.first,since_days=days),
                                       self.hits(ROOT),self.step(finds=[dict(self.find,id=1,company_id=1)])]
                self.cli()
                self.assertNotIn("startPublishedDate",self.send.call_args_list[1].args[2])

    def test_empty_phrase_continues_through_a_long_page(self):
        deep="Members were billed twice again and staff lost two days correcting it."
        hit=dict(results=[dict(url=ROOT,text="x "*3000+deep,title="Minutes")],costDollars={"total":0.004})
        read=self.reply(action="read",reads=[dict(id=1,phrase="")])
        self.send.side_effect=[self.step("search",self.first),hit,read,read,
                               self.step(finds=[dict(self.find,id=1,company_id=1,quote=deep)])]
        self.cli()
        self.assertTrue(self.plan(3)["sources"][0]["more"])
        self.assertIn(deep,self.plan(4)["sources"][0]["text"])
        self.assertEqual(json.loads(self.report.read_text())["candidates"][0]["quote"],deep)

    def test_third_person_harm_is_surfaced_as_a_passage(self):
        deep="The depot reported repeated delays and a backlog of unreconciled orders."
        page=dict(id=1,title="Notice",url=ROOT,date="unknown",highlights=[],text="x "*2000+deep)
        card=self.agent.discovery_cards(dict(pages=[page],batch=[1],read={}))[0]
        self.assertIn(deep,card["passages"][0]["text"])
        self.assertEqual(self.agent.passages(page["text"]),[])

    def test_misquoted_find_is_parked_unverified_and_stays_readable(self):
        wrong=self.step("search",self.next,finds=[dict(self.find,id=1,company_id=1,
                        quote=QUOTE+" invented words")])
        read=self.reply(action="read",reads=[dict(id=1,phrase="")])
        self.send.side_effect=[self.step("search",self.first),self.hits(ROOT),wrong,
                               self.hits("https://other.example/"),read]+[self.step()]*5
        self.cli()
        data=json.loads(self.report.read_text())
        self.assertEqual([(x["status"],x["quote"]) for x in data["leads"]],[("unverified","")])
        self.assertEqual(data["candidates"],[])
        self.assertNotIn("pine.example",self.send.call_args_list[3].args[2]["excludeDomains"])
        self.assertEqual(self.plan(5)["sources"][0]["id"],1)

    def test_saved_leads_are_readable_when_nothing_is_on_screen(self):
        self.send.side_effect=[self.step("search",self.first),self.hits(ROOT),
                               ResearchUnavailable("gemini HTTP 429.")]
        with self.assertRaises(ResearchUnavailable):
            self.cli()
        data=json.loads(self.report.read_text())
        data.update(batch=[],leads=[dict(id=1,url=ROOT,quote=QUOTE,signal="checks",missing="cost",
                                        status="needs_investigation")])
        self.agent.save(self.report,data)
        self.send.side_effect=[self.reply(action="read",reads=[dict(id=1,phrase="")]),
                               self.step(finds=[dict(self.find,id=1,company_id=1)])]
        self.cli()
        self.assertEqual(self.plan(3)["allowed_actions"],["search","read"])
        data=json.loads(self.report.read_text())
        self.assertEqual((len(data["candidates"]),data["leads"],data["usage"]["exa"]),(1,[],1))

    def evaluate(self,name="fresh",searches=1,attempts=3,answer=None):
        self.cli(answer=answer or "AUTHORIZE "+name,extra=(
            "--evaluation",name,"--max-searches",str(searches),"--max-attempts",str(attempts)))

    def history_files(self):
        return {str(p.relative_to(self.root)):p.read_bytes()
                for p in self.root.rglob("*.json")}

    def test_imagined_query_is_rejected_with_fewer_than_three_attempts(self):
        self.send.side_effect=[self.step("search","we keep retyping orders")]
        with patch.object(self.agent,"ATTEMPT_CAP",2):
            self.cli()
        self.assertEqual([c.args[0] for c in self.send.call_args_list],["gemini"])
        self.assertIn("imagined",json.loads(self.report.read_text())["history"][0]["errors"][0])

    def test_evaluation_is_fresh_and_preserves_earlier_history(self):
        self.send.side_effect=[self.step("search",self.first),self.hits(ROOT),
                               self.step(finds=[dict(self.find,id=1,company_id=1)])]
        self.cli()
        # The phase ledger being full does not limit a separately budgeted evaluation.
        self.agent.save(self.phase/"usage.json",[dict(provider="gemini")]*60)
        before=self.history_files()
        self.send.reset_mock()
        self.send.side_effect=[self.step("search",self.next),self.hits("https://other.example/"),
                               self.step()]
        self.evaluate()
        after=self.history_files()
        self.assertEqual({k:after[k] for k in before},before)
        self.assertEqual([c.args[0] for c in self.send.call_args_list],["gemini","exa","gemini"])
        self.assertIn(self.first,self.plan(0)["earlier_queries"])
        self.assertIn("pine.example",self.send.call_args_list[1].args[2]["excludeDomains"])
        data=json.loads((self.phase/"evaluations/fresh/report.json").read_text())
        self.assertEqual((data["usage"]["exa"],data["usage"]["gemini"]),(1,2))

    def test_evaluation_needs_its_own_authorization(self):
        self.evaluate(answer="YES")
        self.send.assert_not_called()
        self.assertFalse((self.phase/"evaluations").exists())

    def test_evaluation_budgets_are_validated_and_fixed(self):
        for searches,attempts in ((0,3),(25,60),(2,4),(1,61)):
            with self.subTest(searches=searches,attempts=attempts):
                with self.assertRaises(ResearchUnavailable):
                    self.evaluate(searches=searches,attempts=attempts)
        self.send.assert_not_called()
        self.send.side_effect=[self.step("search",self.first),ResearchUnavailable("exa timeout.")]
        with self.assertRaises(ResearchUnavailable):
            self.evaluate()
        with self.assertRaisesRegex(ResearchUnavailable,"fixed"):
            self.evaluate(attempts=9)
        # An unresolved charge in one evaluation also blocks starting another.
        with self.assertRaisesRegex(ResearchUnavailable,"charges"):
            self.evaluate("second")
        self.assertEqual(self.send.call_count,2)

    def test_evaluation_budgets_may_exceed_the_original_trial(self):
        replies=[]
        for i in range(5):
            replies.extend([self.step("search","market "+str(i)),
                            self.hits(f"https://m{i}.example/")])
        self.send.side_effect=replies+[self.step()]*6
        self.evaluate(searches=5,attempts=11)
        kinds=[c.args[0] for c in self.send.call_args_list]
        self.assertEqual(kinds.count("exa"),5)
        self.assertEqual(kinds[-1],"gemini")

    def test_every_evaluation_search_keeps_capacity_for_a_failed_review(self):
        self.send.side_effect=[self.step("search",self.first),self.hits(ROOT),
                               ResearchUnavailable("gemini HTTP 429.")]
        with self.assertRaises(ResearchUnavailable):
            self.evaluate()
        self.send.side_effect=[self.step(finds=[dict(self.find,id=1,company_id=1)])]
        self.evaluate()
        self.assertEqual([c.args[0] for c in self.send.call_args_list],["gemini","exa","gemini","gemini"])
        data=json.loads((self.phase/"evaluations/fresh/report.json").read_text())
        self.assertEqual(len(data["candidates"]),1)

    def test_retry_that_spends_review_capacity_blocks_the_search(self):
        limited=ResearchUnavailable("gemini HTTP 429.")
        limited.retry_after=0
        self.send.side_effect=[limited,self.step("search",self.first)]+[self.step()]*3
        with patch("scripts.field_trial.time.sleep"):
            self.evaluate()
        self.assertNotIn("exa",[c.args[0] for c in self.send.call_args_list])
