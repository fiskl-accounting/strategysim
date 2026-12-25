import csv
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from examples.bedrock_pilot import MODELS, REGION, check, main, pilot, policy, resources
from strategysim.growth import Deal, Limits, run

ACCOUNT = "123456789012"


def session():
    def profile(inferenceProfileIdentifier):
        arn, models = resources(ACCOUNT, inferenceProfileIdentifier)
        return dict(status="ACTIVE", inferenceProfileArn=arn, models=[dict(modelArn=m) for m in models])

    aws = Mock(region_name=REGION)
    aws.client.return_value.get_caller_identity.return_value = {"Account": ACCOUNT}
    aws.client.return_value.get_inference_profile.side_effect = profile
    return aws


class PilotTests(unittest.TestCase):
    @patch("examples.bedrock_pilot.pilot")
    def test_profile_is_opt_in(self, run_pilot):
        aws, errors = Mock(), Mock()
        errors.ClientError = errors.BotoCoreError = RuntimeError
        argv = ["bedrock_pilot", "check", "--account", ACCOUNT]
        with patch.dict(sys.modules, {"boto3": aws, "botocore.exceptions": errors}):
            with patch.object(sys, "argv", argv):
                main()
                aws.Session.assert_called_once_with(region_name=REGION)
            with patch.object(sys, "argv", argv + ["--profile", "research"]):
                main()
                aws.Session.assert_called_with(region_name=REGION, profile_name="research")
        self.assertEqual(run_pilot.call_count, 2)

    def test_permissions(self):
        config = policy(ACCOUNT)
        self.assertNotIn("*", json.dumps(config))
        for i, model in enumerate(MODELS.values()):
            profile, bases = resources(ACCOUNT, model)
            a, b = config["Statement"][2*i:2*i+2]
            self.assertEqual(a["Resource"], profile)
            self.assertEqual(set(a["Action"]), {"bedrock:GetInferenceProfile", "bedrock:InvokeModel"})
            self.assertEqual(b["Action"], "bedrock:InvokeModel")
            self.assertEqual(b["Resource"], bases)
            self.assertEqual(b["Condition"]["StringEquals"]["bedrock:InferenceProfileArn"], profile)
        with self.assertRaises(ValueError):
            policy("*")

    def test_wrong_account_or_changed_destinations(self):
        with self.assertRaises(ValueError):
            check(session(), "000000000000")
        aws = session()
        aws.client.return_value.get_inference_profile.side_effect = None
        aws.client.return_value.get_inference_profile.return_value = dict(
            status="ACTIVE", inferenceProfileArn=resources(ACCOUNT, MODELS["nova"])[0],
            models=[{"modelArn": "unexpected"}])
        with self.assertRaises(ValueError):
            check(aws, ACCOUNT)

    @patch("examples.bedrock_pilot.bedrock")
    def test_check_and_caps_do_not_invoke(self, connect):
        pilot(session(), ACCOUNT, "check", None, 0)
        for mode, cap in [("run", 23), ("smoke", 1)]:
            with self.assertRaises(ValueError):
                pilot(session(), ACCOUNT, mode, None, cap)
        connect.assert_not_called()

    @patch("examples.bedrock_pilot.bedrock")
    def test_pilot_and_replay(self, connect):
        def model(model_id, session, on_usage):
            def complete(prompt):
                on_usage({"inputTokens": 300, "outputTokens": 20, "totalTokens": 320})
                answer = dict(direct_share=.5, spend_fraction=.75, rationale="Leave headroom")
                return "```json\n" + json.dumps(answer) + "\n```"
            return complete
        connect.side_effect = model
        with TemporaryDirectory() as tmp:
            for mode, count in [("smoke", 2), ("run", 24)]:
                path = Path(tmp)/mode
                pilot(session(), ACCOUNT, mode, path, count)
                with (path/"usage.csv").open() as f:
                    rows = list(csv.DictReader(f))
                self.assertEqual(len(rows), count)
                self.assertEqual({r["model"] for r in rows}, set(MODELS.values()))
            replay = Path(tmp)/"replay"
            run(Deal(**json.loads((path/"deal.json").read_text())),
                Limits(**json.loads((path/"limits.json").read_text())), replay, {},
                replay=json.loads((path/"decisions.json").read_text()))
            self.assertEqual((path/"months.csv").read_bytes(), (replay/"months.csv").read_bytes())

    @patch("examples.bedrock_pilot.bedrock")
    def test_isolated_smoke(self, connect):
        aws = session()
        connect.return_value.return_value = json.dumps(
            dict(direct_share=.5, spend_fraction=.5, rationale="Check one model"))
        with TemporaryDirectory() as tmp:
            pilot(aws, ACCOUNT, "smoke", Path(tmp)/"one", 1, "haiku")
        aws.client.return_value.get_inference_profile.assert_called_once_with(
            inferenceProfileIdentifier=MODELS["haiku"])
        self.assertEqual(connect.call_args.args[0], MODELS["haiku"])
        connect.return_value.assert_called_once()
        with self.assertRaises(ValueError):
            pilot(aws, ACCOUNT, "run", None, 24, "nova")

    def test_denial_identifies_action_without_identity(self):
        from strategysim.providers import aws_error, bedrock
        class Denied(Exception):
            operation_name = "GetInferenceProfile"
            response = {
                "Error": {"Code": "AccessDeniedException",
                          "Message": f"User arn:aws:iam::{ACCOUNT}:user/private-name denied "
                                     f"bedrock:InvokeModel on arn:aws:bedrock:eu-west-1:{ACCOUNT}:inference-profile/test"},
                "ResponseMetadata": {"RequestId": "example-id"}}
        self.assertIn("GetInferenceProfile", aws_error(Denied()))
        errors = Mock()
        errors.ClientError = errors.BotoCoreError = Denied
        aws = session()
        aws.client.return_value.converse.side_effect = Denied()
        with patch.dict(sys.modules, {"boto3": Mock(), "botocore.config": Mock(),
                                      "botocore.exceptions": errors}):
            with self.assertRaises(ValueError) as caught:
                bedrock(MODELS["nova"], session=aws)("private prompt")
        message = str(caught.exception)
        for token in ("Converse", MODELS["nova"], "bedrock:InvokeModel", "example-id"):
            self.assertIn(token, message)
        for token in (ACCOUNT, "private-name", "private prompt"):
            self.assertNotIn(token, message)
