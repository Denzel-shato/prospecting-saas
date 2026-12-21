import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

from scripts.discovery_agent import Sources,Researcher,run,ResearchUnavailable,CAP
from tests.test_gemini_exa import gem,QUOTE,ROOT


def decision(action,finds=None):
    return gem(dict(action=action,query="order delays",ids=[1],note="check",finds=finds or []))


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
        self.find=dict(id=1,name="Pine",quote=QUOTE,harm="lost time",opportunity="tracking",caveat="unknown size")

    def test_expand_and_bind(self):
        self.model.send.side_effect=[decision("search"),decision("read"),decision("finish",[
            dict(self.find,quote=QUOTE+" invented"),dict(self.find,id=0),self.find,self.find])]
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
        self.model.log=[dict(provider="gemini") for _ in range(CAP-1)]
        self.model.send.side_effect=ResearchUnavailable("gemini HTTP 503.")
        with self.assertRaisesRegex(ResearchUnavailable,"cap"):
            run(self.model,self.exa,self.path,self.r)
        self.model.send.assert_called_once()
        self.exa.send.assert_not_called()

    def test_exclusions(self):
        self.exa.excluded.add("pine.example")
        self.model.send.side_effect=[decision("search"),decision("finish",[self.find])]
        self.assertFalse(run(self.model,self.exa,self.path,self.r)["candidates"])
