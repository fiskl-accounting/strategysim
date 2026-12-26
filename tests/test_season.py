import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from examples import research_lab as lab
from strategysim import growth, season, evaluation


class SeasonalTests(unittest.TestCase):
    def setUp(self):
        self.d = growth.Deal(**lab.read(lab.lab.ROOT/"scenarios/distribution.json"))
        self.l = growth.Limits(**lab.read(lab.lab.ROOT/"scenarios/growth.json"))

    def test_block_and_carry(self):
        market = season.Market(1)
        def ledger(choice):
            return growth.simulate(self.d, self.l, growth.fixed(0), market=market, staffing=choice)[0]
        blocked, helped = ledger("none"), ledger("seasonal")
        self.assertGreater(blocked[11]["waiting_managed"], 0)
        self.assertEqual(blocked[11]["activated_managed"], 0)
        self.assertEqual(blocked[12]["activated_managed"], 0)
        self.assertGreater(blocked[13]["activated_managed"], 0)
        self.assertTrue(0 < helped[11]["activated_managed"] <= 60)
        self.assertEqual(sum(r["fees"] for r in helped), 36000)
        self.assertEqual(season.Market(1, delegation=0).capacity(12, True), 0)
        self.assertEqual(blocked, ledger("none"))
        self.assertNotEqual(blocked, growth.simulate(self.d, self.l, growth.fixed(0), market=season.Market(2))[0])

    def test_direct_and_costs(self):
        rows,_ = growth.simulate(self.d, self.l, growth.fixed(1), market=season.Market(2), buy_quarter=1)
        self.assertGreater(rows[11]["activated_direct"], 0)
        self.assertEqual(sum(r["fees"] for r in rows), 33000)
        self.assertEqual(len(season.controls(self.d,self.l,season.Market(1))),32)

    @patch("examples.ceo_lab.check")
    def test_series(self, check):
        session = Mock()
        account = "123456789012"
        session.client.return_value.get_inference_profile.return_value = dict(
            status="ACTIVE", inferenceProfileArn=f"arn:aws:bedrock:eu-west-1:{account}:inference-profile/{lab.lab.LUNA}")
        calls = []
        def connect(model,session,on_usage,**kwargs):
            if model == lab.lab.LUNA:
                self.assertIn("team", kwargs["luna_schema"]["required"])
            def complete(prompt):
                v = json.loads(prompt.splitlines()[-1])
                self.assertIn("market",v["board"])
                self.assertNotIn("seed",v["board"]["market"])
                calls.append(model)
                on_usage({"totalTokens":5})
                return json.dumps(growth.fixed(.5)(v)|dict(team="seasonal",priority="equal",
                       memory="test",invest=False,forecast=dict.fromkeys(evaluation.METRICS,0)))
            return complete
        with TemporaryDirectory() as tmp, patch("examples.ceo_lab.bedrock",connect):
            args = SimpleNamespace(action="run",account=account,global_luna=True,seasonal=True,
                     max_calls=108,retry_invalid=False,output=Path(tmp)/"out",baseline=None,
                     repeats=3,seed=1,resume=False)
            lab.execute(args,session)
            self.assertEqual(set(calls),set(lab.RESILIENT.values()))
            self.assertEqual(len(calls),108)
            self.assertEqual(len(lab.table(args.output/"benchmarks.csv")),96)
            self.assertEqual(len(lab.table(args.output/"trials.csv")),9)
            self.assertTrue(all(int(r["staffed_months"])==6 for r in lab.table(args.output/"trials.csv")))
            args.resume=True
            lab.execute(args,session)
            self.assertEqual(len(calls),108)

    @patch("examples.ceo_lab.check")
    def test_sonnet_smoke_budget(self, check):
        session = Mock()
        client = session.client.return_value
        plan = growth.fixed(.5)(None) | dict(team="none", priority="equal", invest=False,
                    memory="hold", forecast=dict.fromkeys(evaluation.METRICS, 0))
        client.converse.return_value = dict(stopReason="end_turn", output={"message": {"content": [
            {"reasoningContent": {}}, {"text": json.dumps(plan)}]}})
        errors = Mock(BotoCoreError=RuntimeError, ClientError=RuntimeError)
        with TemporaryDirectory() as tmp, patch.dict("sys.modules", {
                "boto3": Mock(), "botocore.config": Mock(), "botocore.exceptions": errors}):
            args = SimpleNamespace(action="smoke", account="123456789012", global_luna=False,
                sonnet_only=True, seasonal=True, seed=1, max_calls=1, retry_invalid=False,
                output=Path(tmp)/"smoke", baseline=None)
            self.assertEqual(lab.execute(args,session), 1)
            client.converse.assert_called_once()
            request = client.converse.call_args.kwargs
            self.assertEqual(request["modelId"], lab.lab.SONNET)
            self.assertEqual(request["inferenceConfig"], {"maxTokens":16384})
            self.assertEqual(request["additionalModelRequestFields"]["thinking"],
                             {"type":"enabled", "budget_tokens":4096})
            self.assertEqual(list(check.call_args.args[2]), ["sonnet"])
