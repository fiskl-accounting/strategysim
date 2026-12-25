import csv
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from examples.arena import arena
from strategysim.engine import Scenario
from strategysim.learned import trained
from strategysim.providers import provider
from strategysim.quarterly import scripted
from strategysim.tournament import main, match, classic_score, tournament


class TournamentTests(unittest.TestCase):
    def setUp(self):
        self.scenario = Scenario.from_dict(arena())
        self.lineup = {"seat1": ("learned", trained), "seat2": ("adaptive", scripted),
                       "seat3": ("steady", lambda v: scripted(v, False))}

    def test_identical_companies_tie(self):
        lineup = {i: (i, scripted) for i in self.lineup}
        rows, _, _ = match(self.scenario, lineup, 42, 4, scoring="classic")
        self.assertEqual([r["points"] for r in rows], [62.5] * 3)

    def test_loss_and_survival(self):
        rows = [dict(profit=-10, survived=0, mrr_growth=-1, share=0),
                dict(profit=100, survived=1, mrr_growth=1, share=1)]
        classic_score(rows)
        self.assertEqual([r["points"] for r in rows], [0, 100])

    def test_replay_including_quarterly_reports(self):
        result = match(self.scenario, self.lineup, 42, 12)
        replay = {i: (pair[0], self.fail) for i, pair in self.lineup.items()}
        self.assertEqual(result, match(self.scenario, replay, 42, 12, result[2]))
        self.assertEqual(len(result[1]), 36)
        self.assertAlmostEqual(sum(r["share"] for r in result[0]), 1)

    def test_rotations_and_reports(self):
        with TemporaryDirectory() as folder:
            out = Path(folder) / "new"
            summary = tournament(self.scenario, dict(self.lineup.values()), [1, 2], 2, out)
            self.assertEqual([r["games"] for r in summary], [6, 6, 6])
            with (out / "matches.csv").open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len({(r["seed"], r["ceo"], r["company"]) for r in rows}), 18)
            self.assertIn("Quarter 2", (out / "seed-1-rotation-0/board.md").read_text())
            with self.assertRaises(FileExistsError):
                tournament(self.scenario, dict(self.lineup.values()), [1], 1, out)

    @patch("strategysim.providers.post")
    def test_network_disabled_by_default(self, post):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "input.json"
            path.write_text(json.dumps(arena(2)))
            argv = ["cup", str(path), "--entrant", "a=openai:example", "--entrant", "b=steady",
                    "--output", str(path.parent / "game")]
            with patch("sys.argv", argv), patch("sys.stderr"), self.assertRaises(SystemExit):
                main()
            post.assert_not_called()

    @patch.dict(os.environ, OPENAI_API_KEY="fake", GEMINI_API_KEY="fake", ANTHROPIC_API_KEY="fake")
    @patch("strategysim.providers.post")
    def test_provider_protocols(self, post):
        plan = dict(price=40, rd=0, marketing=0, roadmap={}, rationale="Keep cash")
        text = json.dumps(plan)
        for name, response in [
            ("openai", {"choices": [{"message": {"content": text}}]}),
            ("anthropic", {"content": [{"type": "text", "text": text}]}),
            ("gemini", {"candidates": [{"content": {"parts": [{"text": text}]}}]}),
            ("ollama", {"message": {"content": text}}),
        ]:
            post.return_value = response
            self.assertEqual(provider(name, "example")({}), plan)
            self.assertNotIn("fake", str(post.call_args.args[3]))
        self.assertEqual(post.call_count, 4)

    def test_incomplete_lineup_rejected(self):
        with self.assertRaises(ValueError):
            match(self.scenario, {}, 42, 12)
