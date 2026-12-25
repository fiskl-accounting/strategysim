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
                if len(requests) in (13, 15):
                    return ""
                return "My decision is " + json.dumps(decision("x"*701 if len(requests) == 16 else model))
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
            with self.assertRaisesRegex(ValueError, "haiku Q2.*Empty"):
                lab.execute(args)
            self.assertEqual(len(json.loads((two/"decisions.json").read_text())["haiku"]), 1)
            args.resume, args.output, args.max_calls = two, three, 23
            lab.execute(args)
            self.assertEqual(requests.count(lab.EU["nova"]), 12)
            self.assertEqual(len(requests), 38)
            event = json.loads((three/"adjustments.jsonl").read_text())
            self.assertEqual((event["strategy"], event["quarter"]), ("haiku", 2))
            self.assertEqual(len(json.loads((three/"board_packs.json").read_text())
                                 ["haiku"][2]["board"]["prior_memory"]), 600)
            self.assertEqual((one/"decisions.json").read_bytes(), original)
            self.assertEqual(len((three/"usage.csv").read_text().splitlines()), 39)
            self.assertEqual(len(json.loads((three/"board_packs.json").read_text())["haiku"]), 12)
            self.assertIn("haiku55,current haiku,", (three/"comparison.csv").read_text())

    def test_live_memory_formats(self):
        for value in ("x"*701, {"plan": "hold"}, ["one", "two"], " ", None, 43, [], {}):
            raw = decision(value)
            raw["rationale"] = "a"*520
            events = []
            policy = growth.model_policy(lambda _: json.dumps(raw), "forecast", "haiku",
                                         lambda *event: events.append(event))
            plan = policy({"month": 4, "board": {"prior_memory": "hold"}})
            self.assertEqual(events[0][:2], ("haiku", 2))
            self.assertLessEqual(len(plan["memory"]), 600)
            self.assertEqual(len(plan["rationale"]), 500)
            if value in (" ", None, 43, [], {}):
                self.assertEqual(plan["memory"], "hold")
            for k in ("forecast", "priority", "spend_fraction", "direct_share"):
                self.assertEqual(raw[k], plan[k])
        first = decision()
        del first["memory"]
        policy = growth.model_policy(lambda _: json.dumps(first), "memory")
        del first["forecast"], first["priority"]
        self.assertEqual(policy({"month": 1})["memory"], first["rationale"])
        first["spend_fraction"] = 2
        with self.assertRaisesRegex(ValueError, "spend_fraction"):
            policy({"month": 1})

    @patch("examples.ceo_lab.check")
    def test_resume_truncated_haiku55(self, check):
        requests = []

        def connect(model, session, on_usage, max_tokens=4096):
            def complete(prompt):
                requests.append((model, max_tokens))
                failed = len(requests) == 26
                on_usage(dict(maxTokens=max_tokens, stopReason="max_tokens" if failed else "end_turn"))
                if failed:
                    raise ValueError("Truncated decision")
                return json.dumps(decision(model))
            return complete

        with TemporaryDirectory() as folder, patch("examples.ceo_lab.bedrock", connect):
            old, one, two = [Path(folder)/n for n in ("old", "one", "two")]
            growth.run(self.d, self.l, old, {}, replay={n: [growth.fixed(.5)(None)]*12
                       for n in ("nova", "haiku", *growth.STRATEGIES)})
            args = SimpleNamespace(action="run", models=list(lab.EU), max_calls=36,
                                   global_luna=False, baseline=old, output=one,
                                   account="123456789012", information="forecast")
            with self.assertRaisesRegex(ValueError, "Truncated decision"):
                lab.execute(args)
            self.assertEqual(len(json.loads((one/"decisions.json").read_text())["haiku55"]), 1)
            args.resume, args.output, args.max_calls = one, two, 11
            args.haiku55_max_tokens = 16384
            lab.execute(args)
            self.assertEqual(requests[26:], [(lab.EU["haiku55"], 16384)]*11)
            with (two/"usage.csv").open() as f:
                usage = list(csv.DictReader(f))
            self.assertEqual(usage[25]["stop_reason"], "max_tokens")
            self.assertEqual(usage[-1]["max_tokens"], "16384")
            self.assertIn("haiku55,current haiku,", (two/"comparison.csv").read_text())

    def test_q12_retry_cap(self):
        valid = decision() | {"invest": False}
        cached = {"nova": [valid]*11}
        replies = []

        def connect(provider, model):
            def complete(prompt):
                replies.append(prompt)
                if len(replies) == 1:
                    return '{"direct_share": 0.5 "spend_fraction": 1}'
                return json.dumps(valid)
            return complete

        specs = {k:"bedrock:"+v for k,v in lab.EU.items()}
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            g = growth.run
            g(self.d, self.l, root/"success", specs, 26, mode="value", saved=cached,
              connect=connect, retry_invalid=True)
            self.assertEqual(len(replies), 26)
            self.assertEqual(replies[0].splitlines()[-1], replies[1].splitlines()[-1])
            self.assertIn("last response was invalid", replies[1])
            replies.clear()
            with self.assertRaisesRegex(ValueError, "nova Q12"):
                g(self.d, self.l, root/"failure", specs, 25, mode="value", saved=cached,
                  connect=connect, retry_invalid=True)
            self.assertEqual(len(replies), 1)
            self.assertEqual(len(json.loads((root/"failure"/"decisions.json").read_text())["nova"]), 11)

    def test_latest_matching_checkpoint(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for i, mode in enumerate(("value", "value", "forecast")):
                folder = root/f"lab-run-{i}"
                folder.mkdir()
                (folder/"checkpoint.json").write_text(json.dumps({"information": mode}))
            self.assertEqual(lab.latest_checkpoint({"information":"value"}, root), root/"lab-run-1")
