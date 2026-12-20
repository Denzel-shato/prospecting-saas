import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from scripts import field_trial as ft
from tests.test_live_research import Fetch, ROOT
from tests.test_gemini_exa import gem
from vm1.ai_research import ResearchUnavailable

TEXT = "Our orders are manually entered. If you need help please call."
OLD = {"results":[dict(domain="pine.example",url=ROOT,ai_verdict="secret",findings=[])]}


def score(i,label="problem",failure=1,consequence=1,scale=0):
    def ref(n):
        return "NONE" if type(n) is int and n==0 else f"L{n}"
    return dict(id=i,label=label,state="ongoing" if label=="problem" else "no_failure",state_ref="L1",failure_ref=ref(failure),consequence_ref=ref(consequence),scale_ref=ref(scale),
                reason="Demonstration",counter="An alternative exists",alternative="Email alerts",
                question="What is the monthly impact?")


class FieldTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path=Path(folder.name)
        self.send=Mock()
        self.client=ft.Trial(self.path,"fake","",self.send)

    @patch("scripts.field_trial.time.sleep")
    def test_planning_outage_falls_back_without_repeating_search(self,sleep):
        fail=ResearchUnavailable("gemini HTTP 503.")
        plan=dict(sector=ft.SECTORS[0],country=ft.COUNTRIES[0],niche="craft",query="order delays",why="cost")
        self.send.side_effect=[fail,fail,gem(plan),fail,fail,fail]
        folder=self.path/"ledger"
        folder.mkdir()
        send=Mock(return_value=dict(results=[dict(url="https://shop.example/",text=TEXT)],costDollars={"total":0.004}))
        exa=ft.Trial(folder,"","mock",send)
        exa.log=[dict(provider="exa",digest=str(i),cost="0.004") for i in range(ft.MAX_EXA-1)]
        report=ft.run_rounds(self.client,exa,Fetch({}),self.path,OLD,ft.BACKUP)
        self.assertIn("shortlisting",report["interruption"])
        self.assertEqual([c.args[2]["model"] for c in self.send.call_args_list],
                         [ft.BACKUP,ft.BACKUP,ft.MODEL]*2)
        self.assertEqual(sleep.call_count,2)
        self.assertEqual(self.client.count("gemini"),6)
        self.send.side_effect=[gem(dict(picks=[]))]
        report=ft.run_rounds(self.client,ft.Trial(folder,"","",send),Fetch({}),self.path,OLD,ft.BACKUP)
        self.assertIsNone(report["interruption"])
        self.assertEqual(len(report["history"]),1)
        send.assert_called_once()
        self.assertTrue((ft.field_folder(self.path,ft.BACKUP)/"field-report.json").exists())

    @patch("scripts.field_trial.time.sleep")
    def test_planning_failure_keeps_exa_untouched(self,sleep):
        self.send.side_effect=ResearchUnavailable("gemini HTTP 503.")
        exa=ft.Trial(self.path,"","mock",Mock())
        report=ft.run_rounds(self.client,exa,Fetch({}),self.path,OLD,ft.BACKUP)
        self.assertIn("market planning",report["interruption"])
        self.assertEqual(self.send.call_count,3)
        exa.send.assert_not_called()

    def test_no_fallback_on_access_error(self):
        self.send.side_effect=ResearchUnavailable("gemini HTTP 403.")
        with self.assertRaises(ResearchUnavailable):
            ft.plan(self.client,[],ft.BACKUP)
        self.send.assert_called_once()

    @patch("scripts.field_trial.time.sleep")
    def test_429_retry_requires_short_server_delay(self,sleep):
        from scripts import gemini_exa as api
        from io import BytesIO
        from urllib.error import HTTPError
        details={"error":{"details":[{"@type":"type.googleapis.com/google.rpc.RetryInfo","retryDelay":"6.3s"}]}}
        failure=HTTPError("https://example.org",429,"sensitive",{"Retry-After":"5"},BytesIO(json.dumps(details).encode()))
        with patch.object(api,"build_opener") as opener:
            opener.return_value.open.side_effect=failure
            with self.assertRaises(ResearchUnavailable) as caught:
                api.post("gemini","secret",{})
        self.assertEqual(caught.exception.retry_after,7)
        self.send.side_effect=[caught.exception,gem(dict(rows=[score(1)]))]
        ft.rated(self.client,ft.BACKUP,[dict(id=1,lines={1:TEXT})])
        sleep.assert_called_once_with(7)
        for delay in (None,120):
            exc=ResearchUnavailable("gemini HTTP 429.")
            exc.retry_after=delay
            self.send.side_effect=exc
            with self.assertRaisesRegex(ResearchUnavailable,"planning.*429"):
                ft.plan(self.client,[],ft.BACKUP)
        self.assertEqual(self.send.call_count,4)
        self.assertEqual(sleep.call_count,1)

    def test_resume_blocks_cache_miss_and_stops_after_cached_round(self):
        folder=self.path/"ledger"
        folder.mkdir()
        send=Mock(return_value=dict(results=[],costDollars={"total":0.004}))
        exa=ft.Trial(folder,"","mock",send)
        exa.log=[dict(provider="exa",digest=str(i),cost="0.004") for i in range(21)]
        market=dict(sector="logistics",country="Canada",query="Canada delivery notices")
        ft.save(self.path/"field-report.json",dict(history=[],results=[]))
        ft.save(self.path/"pending.json",market)
        r=ft.run_rounds(self.client,exa,Fetch({}),self.path,OLD,pending_only=True)
        self.assertIn("cache missing",r["interruption"])
        self.assertEqual(exa.count("exa"),21)
        send.assert_not_called()
        exa.cache_only_exa=False
        exa.search(market["query"],[])
        r=ft.run_rounds(self.client,ft.Trial(folder,"","",send),Fetch({}),self.path,OLD,pending_only=True)
        self.assertEqual(r["usage"]["exa_attempts"],22)
        self.assertEqual(r["summary"]["countries"],["Canada"])
        self.assertFalse((self.path/"pending.json").exists())
        send.assert_called_once()
        self.send.assert_not_called()

    def test_offline_field_audit(self):
        from contextlib import redirect_stdout
        from io import StringIO
        rows=[dict(domain="a.example",status="unverified",attempts=[dict(outcome="robots_policy")]),
              dict(domain="b.example",status="unverified",attempts=[dict(outcome="read")]),
              dict(domain="c.example",status="review_disagreement",assessments={
                  ft.MODEL:dict(label="problem",state="ongoing",failure=1,consequence=2)})]
        ft.save(self.path/"field-report.json",dict(history=[],results=rows))
        with redirect_stdout(StringIO()) as out:
            ft.audit(self.path)
        for token in ("robots_policy","read without usable text","failure/harm 1 2"):
            self.assertIn(token,out.getvalue())

    def test_current_harm_required(self):
        cases=[dict(id=i,lines={1:"We used to rekey sales.",2:"Latest update."}) for i in range(1,5)]
        self.send.return_value=gem(dict(rows=[
            dict(score(1),state="resolved",state_ref="L2"),
            dict(score(2),state="ongoing",state_ref="L2"),
            dict(score(3),state="unclear"),dict(score(4),state_ref="NONE")]))
        rows=ft.rated(self.client,ft.MODEL,cases)
        self.assertEqual([r["label"] for r in rows],["pass","problem","unknown","unknown"])
        self.assertEqual(rows[0]["original_label"],"problem")
        self.assertEqual(rows[1]["state_line"],2)

    def test_transport_diagnostics_hide_secrets(self):
        from scripts import gemini_exa as api
        from urllib.error import URLError
        import socket
        for cause,reason in [(TimeoutError("secret"),"timeout"),(socket.gaierror("secret"),"DNS"),
                             (ConnectionResetError("secret"),"connection interrupted")]:
            with patch.object(api,"build_opener") as opener:
                opener.return_value.open.side_effect=URLError(cause)
                with self.assertRaisesRegex(ResearchUnavailable,reason) as raised:
                    api.post("gemini","secret",{})
                self.assertNotIn("secret",str(raised.exception))

    @patch("scripts.field_trial.time.sleep")
    def test_resume_after_interrupted_prior_batch(self,sleep):
        report=dict(results=[dict(domain=str(i)) for i in range(15)])
        cache={str(i):[TEXT] for i in range(15)}
        calls=[]
        def reply(provider,key,body):
            self.assertEqual(provider,"gemini")
            cases=json.loads(body["input"].split("DATA\n")[-1])["businesses"]
            calls.append(len(cases))
            if len(calls) in (5,6):
                raise ResearchUnavailable("gemini timeout.")
            rows=[]
            for c in cases:
                kind=dict(ft.CONTROLS).get(c["lines"]["L1"])
                label={"positive":"problem","project":"project"}.get(kind,"pass")
                rows.append(score(c["id"],label))
            return gem(dict(rows=rows))
        self.send.side_effect=reply
        result=ft.compare(self.client,report,cache)
        self.assertFalse(ft.passed(result))
        self.assertTrue(result["prior_pending"])
        sleep.assert_called_once_with(5)
        result=ft.compare(ft.Trial(self.path,"fake","",self.send),report,cache)
        self.assertTrue(ft.passed(result))
        self.assertEqual(calls,[7,7]+[5]*8)
        self.assertEqual(len(result["models"][ft.MODEL]["rows"]),22)

    def test_failed_controls_skip_prior(self):
        self.send.return_value=gem(dict(rows=[score(i,"pass") for i in range(1,8)]))
        result=ft.compare(self.client,OLD,{"pine.example":[TEXT]})
        self.assertFalse(ft.passed(result))
        self.assertTrue(result["prior_pending"])
        self.assertEqual(self.send.call_count,2)

    def test_cache_fallback_filters_by_exact_url(self):
        ft.save(self.path/"exa-1.json",dict(results=[dict(url=ROOT,text=TEXT+"\nCall our team at sales@pine.example"),
              dict(url=ROOT+"unrelated",text="This material should stay out of the report.")]))
        self.assertEqual(ft.cached_passages(OLD,self.path),{"pine.example":[TEXT]})
        self.assertEqual(ft.prior_cases(OLD),[("pine.example",[])])

    def test_identical_inputs_no_provider_search_no_label_leak(self):
        inputs=[]
        def answer(provider,key,body):
            self.assertEqual(provider,"gemini")
            inputs.append(body["input"])
            self.assertNotIn("secret",body["input"])
            self.assertNotIn("control-",body["input"])
            cases=json.loads(body["input"].split("DATA\n")[-1])["businesses"]
            labels=dict(ft.CONTROLS)
            rows=[]
            for case in cases:
                target=labels.get(case["lines"]["L1"])
                label={"positive":"problem","negative":"pass","project":"project"}.get(target,"unknown")
                rows.append(score(case["id"],label))
            return gem(dict(rows=rows))
        self.send.side_effect=answer
        result=ft.compare(self.client,OLD,{"pine.example":[TEXT]})
        self.assertEqual(len(inputs),4)
        self.assertEqual(inputs[2],inputs[3])
        self.assertEqual(inputs[0],inputs[1])
        self.assertTrue(all(x["passed"] for x in result["models"].values()))
        self.assertEqual(result["disagreements"],[])
        ft.compare(self.client,OLD,{"pine.example":[TEXT]})
        self.assertEqual(self.send.call_count,4)

    def test_all_rejections_fail_controls(self):
        self.send.return_value=gem(dict(rows=[score(i+1,"pass") for i in range(len(ft.CONTROLS))]))
        result=ft.compare(self.client,OLD)
        self.assertFalse(any(x["passed"] for x in result["models"].values()))
        self.assertEqual(result["missing_evidence"],["pine.example"])

    def test_bad_refs_never_promote(self):
        for line in (True,-1,2):
            self.send.return_value=gem(dict(rows=[score(1,failure=line)]))
            row = ft.rated(self.client,ft.FLASH,[dict(id=1,lines={1:TEXT+str(line)})])[0]
            self.assertEqual(row["hold"],"invalid_rating")
            self.assertEqual(row["label"],"unknown")
            self.assertEqual(row["failure"],0)
        self.send.return_value=gem(dict(rows=[score(1,consequence=0)]))
        self.assertEqual(ft.rated(self.client,ft.FLASH,[dict(id=1,lines={1:TEXT})])[0]["label"],"unknown")

    def test_repeated_sector_or_country_stops_before_search(self):
        history=[dict(sector="manufacturing",country="UK",query="previous")]
        for sector,country in [("manufacturing","USA"),("agriculture","UK")]:
            self.send.return_value=gem(dict(sector=sector,country=country,niche="new",query="orders",why="scale"))
            with self.assertRaises(ResearchUnavailable):
                ft.plan(self.client,history+[dict(sector="repair",country="Australia",query=sector)])
        self.assertEqual(self.client.count("exa"),0)

    def test_agreement_requires_grounding_and_no_automatic_outreach(self):
        for a,b,expected in [(score(1),score(1,"pass"),"review_disagreement"),
                             (score(1),score(1),"scale_unknown"),
                             (score(1,scale=1),score(1,scale=1),"scope_review")]:
            site=ft.Site("pine.example",Fetch({ROOT:"<p>"+TEXT+"</p>"}))
            site.read(ROOT)
            client=Mock()
            client.call.side_effect=[dict(rows=[a]),dict(rows=[b]),dict(people=[])]
            row=ft.investigate(client,[site])[0]
            self.assertEqual(row["status"],expected)
            self.assertEqual(row["outreach"],"hold")
            self.assertEqual(row["assessments"][ft.FLASH]["citations"]["failure"]["excerpt"],TEXT)

    def test_access_denial_does_not_become_no_pain(self):
        f=Fetch({ROOT:"robots_policy"})
        site=ft.Site("pine.example",f)
        site.read(ROOT)
        site.read(ROOT+"other")
        self.assertEqual(ft.investigate(self.client,[site])[0]["status"],"unverified")
        self.assertEqual(f.calls,[ROOT])
        self.send.assert_not_called()

    def test_five_batches_and_resume_with_previous_ledger(self):
        pages={}
        replies=[]
        hits=[]
        for i in range(5):
            urls=[f"https://shop{i}{j}.example/" for j in range(4)]
            pages.update({u:"<p>"+TEXT+"</p>" for u in urls})
            hits.append(dict(results=[dict(url=u,text=TEXT) for u in urls],costDollars={"total":0.004}))
            replies.extend([gem(dict(sector=ft.SECTORS[i],country=ft.COUNTRIES[i%4],
                                     query="trade orders",niche=f"craft {i}",why="scale")),
                            gem(dict(picks=[1,2,3,4]))])
            replies.extend([gem(dict(rows=[score(j+1,"pass") for j in range(4)]))]*2)
        self.send.side_effect=replies
        folder=self.path/"usage"
        folder.mkdir()
        exa_client=ft.Trial(folder,"","mock",Mock(side_effect=hits))
        exa_client.log=[dict(provider="exa",digest=str(i),cost="0.004") for i in range(18)]
        for _ in range(2):
            r=ft.run_rounds(self.client,exa_client,Fetch(pages),self.path,OLD)
            self.assertEqual(r["summary"]["domains"],20)
            self.assertEqual(len(r["summary"]["countries"]),4)
            self.assertEqual(r["usage"]["exa_attempts"],23)
            self.assertEqual(r["usage"]["exa_reserved_usd"],"0.092")
        self.assertEqual(exa_client.send.call_count,5)

    def test_buyer_model_cannot_invent_direct_email(self):
        site=ft.Site("pine.example",Fetch({ROOT:"<p>Alex Birch</p><p>Managing Director</p>"}))
        site.read(ROOT)
        person=dict(domain=site.domain,name="Alex Birch",role="Managing Director",start=1,end=2,
                    email="alex@pine.example")
        client=Mock()
        client.call.return_value=dict(people=[person])
        self.assertIsNone(ft.buyers(client,[site])[site.domain][0]["published_email"])
        person["name"]="No Such Person"
        self.assertFalse(ft.buyers(client,[site]))

    def test_no_following_unobserved_links_or_reinterpreting_access_blocks(self):
        site=ft.Site("pine.example",Fetch({ROOT:'<a href="/ordering">Our instructions</a>'
                                            '<a href="https://other.example/faq">Third party</a>'}))
        site.read(ROOT)
        self.assertEqual(site.options(),[ROOT+"ordering"])
        client=Mock()
        client.call.return_value=dict(choices=[dict(domain=site.domain,picks=[2])])
        with self.assertRaises(ResearchUnavailable):
            ft.follow(client,[site])
        self.assertEqual(len(site.attempts),1)

    def test_cached_batch_only_repairs_invalid_case(self):
        cases=[dict(id=i,lines={1:TEXT}) for i in range(1,23)]
        original=[score(i) for i in range(1,23)]
        original[13]=score(14,scale=14)
        self.send.return_value=gem(dict(rows=original))
        ft.request_ratings(self.client,ft.MODEL,cases)
        self.send.reset_mock()
        self.send.return_value=gem(dict(rows=[score(14,scale=1)]))
        restarted=ft.Trial(self.path,"fake","",self.send)
        rows=ft.rated(restarted,ft.MODEL,cases)
        self.assertEqual(len(rows),22)
        self.assertEqual(self.send.call_count,1)
        provider,_,body=self.send.call_args.args
        self.assertEqual(provider,"gemini")
        subset=json.loads(body["input"].split("DATA\n")[-1])["businesses"]
        self.assertEqual([c["id"] for c in subset],[14])
        self.assertEqual(rows[13]["scale"],1)
        self.assertTrue(rows[13]["repaired"])
        self.assertIn("scale",rows[13]["validation_issues"])
        self.assertEqual([r["scale"] for r in rows[:13]+rows[14:]],[0]*21)
        self.assertEqual(ft.rated(restarted,ft.MODEL,cases),rows)
        self.assertEqual(self.send.call_count,1)

    def test_bad_control_does_not_count_as_a_pass(self):
        def respond(provider,key,body):
            data=json.loads(body["input"].split("DATA\n")[-1])
            expected=dict(ft.CONTROLS)
            rows=[]
            for c in data["businesses"]:
                category=expected[c["lines"]["L1"]]
                label={"positive":"problem","negative":"pass","project":"project"}[category]
                rows.append(score(c["id"],label,scale=2 if category=="negative" else 0))
            return gem(dict(rows=rows))
        self.send.side_effect=respond
        result=ft.compare(self.client,OLD)
        for model in result["models"].values():
            self.assertEqual(model["positive_controls_found"],3)
            self.assertEqual(len(model["validation_holds"]),3)
            self.assertFalse(model["passed"])

    def test_failed_repair_keeps_siblings_and_no_cross_case_substitution(self):
        cases=[dict(id=i,lines={1:TEXT}) for i in (1,2)]
        for repair in (dict(rows=[score(1)]),ResearchUnavailable("quota")):
            client=Mock()
            client.call.side_effect=[dict(rows=[score(1),score(2,failure=-1)]),repair]
            rows=ft.rated(client,ft.MODEL,cases)
            self.assertEqual((rows[0]["id"],rows[0]["failure"],rows[0]["label"]),(1,1,"problem"))
            self.assertEqual(rows[1]["hold"],"invalid_rating")
            self.assertEqual(rows[1]["id"],2)
            self.assertEqual(client.call.call_count,2)

    def test_metric_values_cannot_be_references(self):
        cases=[dict(id=i,lines={1:ft.CONTROLS[i+3][0]}) for i in (1,2,3)]
        self.send.return_value=gem(dict(rows=[score(i,scale=1) for i in (1,2,3)]))
        rows=ft.rated(self.client,ft.MODEL,cases)
        self.assertEqual([r["scale"] for r in rows],[1,1,1])
        body=self.send.call_args.args[2]
        fields=body["response_format"]["schema"]["properties"]["rows"]["items"]["properties"]
        for key in ("failure_ref","consequence_ref","scale_ref"):
            self.assertEqual(fields[key],{"type":"string","enum":["NONE","L1"]})
        for i,quantity in enumerate((18,27,2),1):
            bad=dict(score(i),scale_ref=quantity)
            client=Mock()
            client.call.return_value=dict(rows=[bad])
            result=ft.rated(client,ft.FLASH,[cases[i-1]])
            self.assertEqual(result[0]["hold"],"invalid_rating")

    @patch("scripts.field_trial.time.sleep")
    def test_transient_503_retries_once(self,sleep):
        self.send.side_effect=[ResearchUnavailable("gemini HTTP 503. Service unavailable"),gem(dict(rows=[score(1)]))]
        rows=ft.rated(self.client,ft.FLASH,[dict(id=1,lines={1:TEXT})])
        self.assertEqual(rows[0]["label"],"problem")
        self.assertEqual(self.send.call_count,2)
        sleep.assert_called_once_with(5)

    def test_offline_original_labels_do_not_authorize_anything(self):
        _,items,cases=ft.comparison_cases(OLD)
        rows=[]
        for c,(name,_,_) in zip(cases,items):
            row=dict(score(c["id"]),failure=1,consequence=1,scale=18 if name=="control-4" else 0)
            rows.append(row)
        self.send.return_value=gem(dict(rows=rows))
        ft.ask(self.client,ft.MODEL,ft.SCORES,ft.RUBRIC,businesses=cases)
        self.send.reset_mock()
        old=ft.original_diagnostics(self.path,OLD)
        self.assertEqual(old[ft.MODEL]["control-4"],dict(original_label="problem",invalid_fields=["scale"]))
        self.assertNotIn(ft.FLASH,old)
        self.send.assert_not_called()

    @patch("scripts.field_trial.time.sleep")
    def test_repeated_503_preserves_cache_and_backup_uses_identical_input(self,sleep):
        def reply(provider,key,body):
            self.assertEqual(provider,"gemini")
            if body["model"]==ft.FLASH:
                raise ResearchUnavailable("gemini HTTP 503. Service unavailable")
            cases=json.loads(body["input"].split("DATA\n")[-1])["businesses"]
            expected=dict(ft.CONTROLS)
            rows=[]
            for c in cases:
                kind=expected[c["lines"]["L1"]]
                rows.append(score(c["id"],{"positive":"problem","negative":"pass","project":"project"}[kind]))
            return gem(dict(rows=rows))
        self.send.side_effect=reply
        saved=[]
        result=ft.compare(self.client,OLD,checkpoint=lambda r:saved.append(json.loads(json.dumps(r))))
        self.assertTrue(saved[0]["models"][ft.MODEL]["passed"])
        self.assertFalse(ft.passed(saved[0]))
        self.assertFalse(ft.passed(result))
        self.assertIsNone(result["disagreements"])
        self.assertIn(ft.FLASH,result["unavailable"])
        self.assertEqual(self.send.call_count,3)
        sleep.assert_called_once_with(5)
        backup=ft.compare(self.client,OLD,reviewer=ft.BACKUP)
        self.assertTrue(ft.passed(backup))
        self.assertEqual(backup["input_hash"],result["input_hash"])
        self.assertEqual(self.send.call_count,4)
        self.assertEqual(self.send.call_args.args[2]["model"],ft.BACKUP)
        self.assertEqual(self.send.call_args.args[2]["input"],self.send.call_args_list[0].args[2]["input"])

    def test_offline_cli_never_calls_a_provider(self):
        from contextlib import redirect_stdout
        from io import StringIO
        ft.save(self.path/"report.json",dict(OLD,usage=dict(exa_attempts=0)))
        ft.save(self.path/"usage.json",[])
        with patch.object(ft,"ROOT",self.path),patch("sys.argv",["trial","--offline"]),\
             patch.object(ft.Trial,"call",side_effect=AssertionError),redirect_stdout(StringIO()) as out:
            ft.main()
        self.assertIn("Controls passed incomplete",out.getvalue())
        result=json.loads((self.path/"phase2/comparison-current-offline.json").read_text())
        self.assertFalse(result["passed"])
        self.assertEqual(len(result["unavailable"]),2)
