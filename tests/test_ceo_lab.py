import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from examples import ceo_lab as lab
from strategysim import evaluation as ev, growth


def decision(note="Keep a buffer"):
    return growth.fixed(.5)(None) | dict(memory=note, priority="equal",
                                         forecast=dict.fromkeys(ev.METRICS, 0))


class LabTests(unittest.TestCase):
    def setUp(self):
        self.d = growth.Deal(**json.loads((lab.ROOT/"scenarios/distribution.json").read_text()))
        self.l = growth.Limits(**json.loads((lab.ROOT/"scenarios/growth.json").read_text()))

    def test_validation(self):
        for bad in (dict(memory=" "), dict(priority="unknown"), dict(forecast={}),
                    dict(forecast=dict.fromkeys(ev.METRICS, float("nan")))):
            with self.assertRaises(ValueError):
                growth.validate(decision() | bad, "forecast")
        with self.assertRaises(ValueError):
            growth.validate(decision(), "classic")

    def test_live_extra_metadata_and_strict_replay(self):
        reply = decision() | {"confidence": 0.9}
        with patch("sys.stderr") as err:
            policy = growth.model_policy(lambda _: json.dumps(reply), "forecast", "haiku55")
            self.assertEqual(policy({"month": 1}), decision())
            self.assertIn("confidence", str(err.write.call_args_list))
        with self.assertRaisesRegex(ValueError, "unexpected.*confidence"):
            growth.validate(reply, "forecast")
        reply["direct_share"] = 2
        with self.assertRaisesRegex(ValueError, "haiku55 Q2.*direct_share"):
            policy({"month": 4})

    def test_missing_key_no_retry(self):
        reply = decision()
        reply["reason"] = reply.pop("rationale")
        with patch("strategysim.growth.completion") as factory:
            complete = factory.return_value
            complete.return_value = json.dumps(reply)
            policy = growth.model_policy(complete, "forecast", "haiku55")
            with self.assertRaisesRegex(ValueError, "haiku55 Q1.*Missing.*rationale.*unexpected.*reason"):
                policy({"month": 1})
            complete.assert_called_once()
            self.assertIn(", ".join(ev.decision_keys("forecast")), complete.call_args.args[0])

    def test_information_levels(self):
        for mode in ev.MODES:
            views = []

            def policy(v):
                views.append(v)
                if mode == "forecast":
                    return decision()
                plan = growth.fixed(.5)(v)
                if mode == "memory":
                    plan["memory"] = "Stay balanced"
                return plan

            rows, _ = growth.simulate(self.d, self.l, policy, mode=mode)
            self.assertEqual(rows, growth.simulate(self.d, self.l, growth.fixed(.5))[0])
            self.assertEqual("board" in views[0], mode != "classic")
            if mode != "classic":
                self.assertIsNone(views[0]["board"]["prior"])
                self.assertEqual(views[-1]["board"]["months_left"], 3)
                self.assertEqual("history" in views[1]["board"], mode != "board")

    def test_budget_before_aws(self):
        args = SimpleNamespace(action="run", models=list(lab.EU), max_calls=35, global_luna=False, information="forecast")
        with self.assertRaisesRegex(ValueError, "36"):
            lab.execute(args)

    @patch("examples.ceo_lab.check")
    def test_comparison_and_replay(self, check):
        seen = []

        def connect(model, session, on_usage):
            def complete(prompt):
                v = json.loads(prompt.splitlines()[-1])["board"]
                seen.append(v)
                self.assertEqual(len(v["history"]), v["quarter"]-1)
                self.assertEqual(v["prior_memory"], model if v["quarter"] > 1 else None)
                if v["quarter"] > 1:
                    self.assertEqual(v["prior_errors"]["spend"], 36000)
                on_usage({"totalTokens": 100})
                return json.dumps(decision(model))
            return complete

        with TemporaryDirectory() as folder:
            old, new, replay = [Path(folder)/n for n in ("old", "new", "replay")]
            growth.run(self.d, self.l, old, {}, replay={n: [growth.fixed(.5)(None)]*12
                       for n in ("nova", "haiku", *growth.STRATEGIES)})
            args = SimpleNamespace(action="run", models=list(lab.EU), max_calls=36,
                                   global_luna=False, baseline=old, output=new,
                                   account="123456789012", information="forecast")
            with patch("examples.ceo_lab.bedrock", connect):
                lab.execute(args)
            self.assertEqual(len(seen), 36)
            self.assertIn("haiku55,current haiku,", (new/"comparison.csv").read_text())
            with (new/"evaluation.csv").open() as f:
                scores = {r["strategy"]: r for r in csv.DictReader(f)}
            self.assertAlmostEqual(float(scores["hybrid"]["pause_contribution_delta"]), 35798.68, places=2)
            self.assertEqual(scores["hybrid"]["spend_mae"], "")
            self.assertEqual(float(scores["nova"]["spend_mae"]), 36000)
            self.assertEqual(scores["haiku55"]["priority_matches"], "12")
            growth.run(self.d, self.l, replay, {}, replay=json.loads((new/"decisions.json").read_text()))
            for key in ("months.csv", "evaluation.csv", "board_packs.json"):
                self.assertEqual((new/key).read_bytes(), (replay/key).read_bytes())
            ledger = old/"months.csv"
            ledger.write_text(ledger.read_text().replace("6000.0,", "6001.0,", 1))
            with self.assertRaisesRegex(ValueError, "mismatch"):
                lab.baseline(old, self.d, self.l)

    def test_response_formatting(self):
        raw = json.dumps(decision())
        for text in (raw, "Here is my plan.\n```json\n"+raw+"\n```", "\ufeff"+raw):
            self.assertEqual(growth.parse_response(text), decision())
        for text in ("", "unavailable", raw+raw, "["+raw+"]", '{"bad": '+raw):
            with self.assertRaises(ValueError):
                growth.parse_response(text)

    @patch("examples.ceo_lab.check")
    def test_resume_old_run_then_partial_quarter(self, check):
        requests = []

        def connect(model, session, on_usage):
            def complete(prompt):
                requests.append(model)
                on_usage({"totalTokens": 123})
                if len(requests) in (13, 16):
                    return ""
                return "My decision is " + json.dumps(decision(model))
            return complete

        with TemporaryDirectory() as folder, patch("examples.ceo_lab.bedrock", connect):
            old, one, two, three = [Path(folder)/n for n in ("old", "one", "two", "three")]
            growth.run(self.d, self.l, old, {}, replay={n: [growth.fixed(.5)(None)]*12
                       for n in ("nova", "haiku", *growth.STRATEGIES)})
            args = SimpleNamespace(action="run", models=list(lab.EU), max_calls=36,
                                   global_luna=False, baseline=old, output=one,
                                   account="123456789012", information="forecast")
            with self.assertRaisesRegex(ValueError, "haiku Q1.*Empty"):
                lab.execute(args)
            (one/"checkpoint.json").unlink()  # simulate pre-checkpoint v0.9
            original = (one/"decisions.json").read_bytes()
            args.resume, args.output, args.max_calls = one, two, 23
            with self.assertRaisesRegex(ValueError, "24"):
                lab.execute(args)
            args.max_calls = 24
            with self.assertRaisesRegex(ValueError, "haiku Q3.*Empty"):
                lab.execute(args)
            self.assertEqual(len(json.loads((two/"decisions.json").read_text())["haiku"]), 2)
            args.resume, args.output, args.max_calls = two, three, 22
            lab.execute(args)
            self.assertEqual(requests.count(lab.EU["nova"]), 12)
            self.assertEqual(len(requests), 38)
            self.assertEqual((one/"decisions.json").read_bytes(), original)
            self.assertEqual(len((three/"usage.csv").read_text().splitlines()), 39)
            self.assertEqual(len(json.loads((three/"board_packs.json").read_text())["haiku"]), 12)
            self.assertIn("haiku55,current haiku,", (three/"comparison.csv").read_text())
