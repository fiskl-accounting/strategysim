import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from examples import research_lab as lab
from strategysim import evaluation, growth, research, providers


def decision():
    return dict(direct_share=.5, spend_fraction=1, rationale="No new acquisition spending.",
                forecast=dict.fromkeys(evaluation.METRICS, 0), priority="direct", invest=False,
                memory="test the channel")


class ResearchTests(unittest.TestCase):
    def test_policy(self):
        text = json.dumps(lab.policy("123456789012"))
        self.assertIn("global.openai.gpt-5.6-luna", text)
        self.assertIn("bedrock:::foundation-model/openai.gpt-5.6-luna", text)
        self.assertNotIn("haiku-4-5", text)
        self.assertNotIn("*", text)

    def test_guard(self):
        with self.assertRaisesRegex(ValueError, "outside"):
            lab.execute(SimpleNamespace(action="run", global_luna=False))

    def test_consistency(self):
        entry = dict(board={"quarter":1}, decision=decision(), actual={"spend":36000})
        flags = next(research.audit("test", [entry]))["flags"]
        self.assertEqual(flags, "priority_vs_allocation|forecast_vs_spend|possible_pause_vs_spend")

    @patch("examples.ceo_lab.check")
    def test_series(self, check):
        account = "123456789012"
        session = Mock()
        session.client.return_value.get_inference_profile.return_value = dict(
            status="ACTIVE", inferenceProfileArn=f"arn:aws:bedrock:eu-west-1:{account}:inference-profile/{lab.lab.LUNA}")
        calls = []
        def connect(model, session, on_usage, **kwargs):
            self.assertEqual("luna_schema" in kwargs, model == lab.lab.LUNA)
            def complete(prompt):
                board = json.loads(prompt.splitlines()[-1])["board"]
                self.assertIn("strategic hypothesis", prompt)
                self.assertEqual(board["strategy_note"], None if board["quarter"] == 1 else model)
                calls.append(model)
                on_usage({"totalTokens": 5})
                if len(calls) == 42:
                    return "malformed"
                return json.dumps(decision() | {"memory":model})
            return complete

        with TemporaryDirectory() as tmp, patch("examples.ceo_lab.bedrock", connect):
            root = Path(tmp)
            old = root/"old"
            d = growth.Deal(**lab.read(lab.lab.ROOT/"scenarios/distribution.json"))
            limits = growth.Limits(**lab.read(lab.lab.ROOT/"scenarios/growth.json"))
            growth.run(d, limits, old, {}, replay={k:[decision()]*12 for k in ("nova","haiku55")})
            args = SimpleNamespace(action="run", account=account, baseline=old, output=root/"new",
                                   max_calls=107, retry_invalid=False, global_luna=True, repeats=3, resume=False)
            with self.assertRaisesRegex(ValueError, "108"):
                lab.execute(args, session)
            args.max_calls = 108
            with self.assertRaisesRegex(ValueError, "nova Q6"):
                lab.execute(args, session)
            args.resume = True
            args.max_calls = 67
            lab.execute(args, session)
            with lab.ZipFile(args.output/"results.zip") as z:
                self.assertIsNone(z.testzip())
                self.assertNotIn("series.json", z.namelist())
                self.assertEqual(sum(n.endswith("usage.csv") for n in z.namelist()), 3)
            self.assertEqual(len(calls), 109)
            self.assertEqual(set(calls), set(lab.MODELS.values()))
            self.assertEqual(len(lab.table(args.output/"trials.csv")), 9)
            self.assertEqual(len(lab.table(args.output/"benchmarks.csv")), 6)
            self.assertEqual(len(lab.table(args.output/"trial-002-0002"/"consistency.csv")), 36)
            for r in lab.table(args.output/"standings.csv"):
                self.assertEqual(float(r["sample_sd"]), 0)
                self.assertEqual(r["trials"], "3")
            lab.execute(args, session)
            self.assertEqual(len(calls), 109)

    def test_luna_strict_converse(self):
        session = Mock()
        client = session.client.return_value
        members = client.meta.service_model.operation_model.return_value.input_shape
        members.members = {}
        schema = evaluation.value_schema()
        exceptions = Mock(BotoCoreError=RuntimeError, ClientError=RuntimeError)
        with patch.dict("sys.modules", {"boto3": Mock(), "botocore.config": Mock(),
                                        "botocore.exceptions": exceptions}):
            with self.assertRaisesRegex(ValueError, "newer boto3"):
                providers.bedrock(lab.lab.LUNA, session=session, luna_schema=schema)
            members.members = {"outputConfig": True}
            call = providers.bedrock(lab.lab.LUNA, session=session, luna_schema=schema)
            client.converse.return_value = dict(stopReason="end_turn", output={
                "message": {"content": [{"text":json.dumps(decision())}]}})
            growth.validate(json.loads(call("Q2")), "value")
            args = client.converse.call_args.kwargs
            fmt = args["outputConfig"]["textFormat"]
            self.assertEqual(fmt["type"], "json_schema")
            self.assertTrue(args["additionalModelRequestFields"]["text"]["format"]["strict"])
            body = json.loads(fmt["structure"]["jsonSchema"]["schema"])
            self.assertEqual(body["required"], evaluation.decision_keys("value"))
            self.assertEqual(body["properties"]["priority"]["enum"], ["direct","firms","equal","pause"])
            for node in (body, body["properties"]["forecast"]):
                self.assertFalse(node["additionalProperties"])
                self.assertEqual(set(node["required"]), set(node["properties"]))
