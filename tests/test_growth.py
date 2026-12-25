import json
from dataclasses import replace
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from strategysim.growth import Deal, Limits, fixed, paced, run, simulate, summarise
from strategysim.providers import bedrock, completion

ROOT = Path(__file__).resolve().parents[1] / "scenarios"


class GrowthTests(unittest.TestCase):
    def setUp(self):
        self.d = Deal(**json.loads((ROOT/"distribution.json").read_text()))
        self.l = Limits(**json.loads((ROOT/"growth.json").read_text()))

    def test_delays_and_ramp(self):
        rows, plans = simulate(self.d, self.l, fixed(.5))
        self.assertEqual(len(plans), 12)
        self.assertEqual(rows[0]["mrr"], 0)
        self.assertEqual(rows[1]["signed_direct"], 30)
        self.assertEqual(rows[2]["firms"], 0)
        self.assertEqual(rows[3]["firms"], 3)
        self.assertEqual(rows[3]["activated_managed"], 20)
        self.assertEqual(rows[3]["future_migrations"], 100)

    def test_no_reinvestment(self):
        for share in (0, .5, 1):
            rows, _ = simulate(self.d, replace(self.l, reinvest=0), fixed(share))
            self.assertAlmostEqual(summarise(rows, self.l)["acquisition"], self.l.budget)
            self.assertEqual(rows[-1]["spendable"], 0)

    def test_cash_and_capacity(self):
        for share in (0, .5, 1):
            cash = funding = self.l.budget
            rows, _ = simulate(self.d, self.l, fixed(share))
            for r in rows:
                spend = r["direct_spend"] + r["firm_spend"]
                self.assertLessEqual(spend, min(funding, self.l.monthly_sales_limit))
                self.assertLessEqual(r["activated_direct"]+r["activated_managed"], 120.000001)
                self.assertAlmostEqual(r["cash"], cash-spend+r["mrr"]-r["service_and_migration"])
                self.assertLessEqual(r["spendable"], r["cash"])
                cash, funding = r["cash"], r["spendable"]
            self.assertGreater(summarise(rows, self.l)["reinvested"], 0)

    def test_exiting_firms_remove_queue_and_future(self):
        d = replace(self.d, firm_exit=1)
        rows, _ = simulate(d, replace(self.l, onboarding_slots=1), fixed(0))
        for r in rows[3:]:
            self.assertEqual(r["firms"], 6)
            self.assertEqual(r["managed"], 1)
            self.assertEqual(r["waiting_managed"], 39)
            self.assertEqual(r["future_migrations"], 200)

    def test_pacing(self):
        rows, _ = simulate(self.d, self.l, paced(.5))
        self.assertEqual(rows[0]["direct_spend"], 4800)
        self.assertEqual(rows[-1]["waiting_managed"], 0)

    def test_validation(self):
        for bad in (dict(reinvest=1.5), dict(onboarding_slots=False), dict(direct_delay=-1)):
            with self.assertRaises(ValueError):
                replace(self.l, **bad)
        for bad in (fixed(-.1), fixed(float("nan")), lambda _: {}):
            with self.assertRaises(ValueError):
                simulate(self.d, self.l, bad)

    @patch("strategysim.growth.completion")
    def test_call_cap_and_offline_replay(self, complete):
        with TemporaryDirectory() as tmp:
            one, two = Path(tmp)/"one", Path(tmp)/"two"
            specs = {"alice": "bedrock:one", "bob": "ollama:two"}
            d = replace(self.d, months=4)
            with self.assertRaises(ValueError):
                run(d, self.l, one, specs, max_calls=3)
            complete.assert_not_called()
            complete.return_value.return_value = json.dumps(fixed(.5)(None))
            run(d, self.l, one, specs, max_calls=4)
            self.assertEqual(complete.return_value.call_count, 4)
            run(d, self.l, two, {}, replay=json.loads((one/"decisions.json").read_text()))
            self.assertEqual(complete.return_value.call_count, 4)
            self.assertEqual((one/"months.csv").read_bytes(), (two/"months.csv").read_bytes())

    def test_bedrock_converse(self):
        aws, config, errors = Mock(), Mock(), Mock()
        errors.ClientError = errors.BotoCoreError = RuntimeError
        client = aws.client.return_value
        client.converse.return_value = {"output": {"message": {"content": [{"text": "ok"}]}}}
        with patch.dict(sys.modules, {"boto3": aws, "botocore.config": config, "botocore.exceptions": errors}):
            invoke = completion("bedrock", "example:model")
            self.assertEqual(invoke("hello"), "ok")
            self.assertEqual(client.converse.call_args.kwargs["modelId"], "example:model")
            self.assertEqual(config.Config.call_args.kwargs["retries"]["total_max_attempts"], 1)
            for model in ("eu.anthropic.claude-haiku-5-5", "global.openai.gpt-5.6-luna"):
                self.assertEqual(completion("bedrock", model)("hello"), "ok")
                self.assertEqual(client.converse.call_args.kwargs["inferenceConfig"], {"maxTokens": 4096})
            records = []
            client.converse.return_value = {"stopReason": "max_tokens", "usage": {"outputTokens": 16384}}
            limited = bedrock("eu.anthropic.claude-haiku-5-5", max_tokens=16384, on_usage=records.append)
            with self.assertRaisesRegex(ValueError, "Truncated.*maxTokens=16384"):
                limited("test")
            self.assertEqual(client.converse.call_args.kwargs["inferenceConfig"], {"maxTokens": 16384})
            self.assertEqual(records[0]["stopReason"], "max_tokens")
            client.converse.side_effect = RuntimeError()
            with self.assertRaises(ValueError):
                invoke("test")
