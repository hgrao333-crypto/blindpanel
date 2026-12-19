"""No network: readers and judges are plain functions.  python -m unittest discover -s tests"""
import json
import re
import tempfile
import unittest
from pathlib import Path

import blindpanel as bp
from blindpanel import checks


def fake_reader(scores_by_text):
    """A reader that scores each script by looking up its text."""
    def reader(prompt):
        out = {}
        for letter, body in re.findall(r"SCRIPT ([A-Z])[^\n]*\n(.*?)(?=\n\nSCRIPT |\n\nFor each script)", prompt, re.S):
            v = scores_by_text[body.strip()]
            out[letter] = {"overall": v, "clarity": v - 1}
        return json.dumps({"scores": out, "weakness": {k: "w" for k in out}})
    return reader


class Panel(unittest.TestCase):
    refs = {"r1": "ref one text.", "r2": "ref two text."}

    def test_sheets_shuffle_and_fresh_letters(self):
        sheets = bp.build_sheets("cand text.", self.refs, readers=3, seed=1)
        letters = [set(s.key) for s in sheets]
        self.assertTrue(all(not (letters[0] & l) for l in letters[1:]), "letters must differ per reader")
        for s in sheets:
            self.assertNotIn("candidate", s.prompt)
            self.assertNotIn("r1", s.prompt)
            self.assertNotIn("I", "".join(s.key))

    def test_mean_margin_and_verdict(self):
        table = {"cand text.": 8.6, "ref one text.": 7.4, "ref two text.": 6.0}
        res = bp.run_panel("cand text.", self.refs, lambda i: fake_reader(table), readers=3, threshold=8.5)
        self.assertEqual(res.mean, 8.6)
        self.assertEqual(res.best_reference, ("r1", 7.4))
        self.assertEqual(res.margin, 1.2)
        self.assertEqual(res.verdict, "PASS")
        self.assertIn("margin over best reference 1.2", res.table())

    def test_failed_reader_leaves_it_unchecked(self):
        table = {"cand text.": 9.0, "ref one text.": 7.0, "ref two text.": 6.0}
        def factory(i):
            if i == 0:
                return lambda p: (_ for _ in ()).throw(RuntimeError("down"))
            return fake_reader(table)
        res = bp.run_panel("cand text.", self.refs, factory, readers=3, threshold=8.5)
        self.assertTrue(res.verdict.startswith("UNCHECKED"))

    def test_bar_is_strictly_over(self):
        table = {"cand text.": 8.5, "ref one text.": 7.0, "ref two text.": 6.0}
        res = bp.run_panel("cand text.", self.refs, lambda i: fake_reader(table), readers=3, threshold=8.5)
        self.assertEqual(res.verdict, "FAIL")


class Duel(unittest.TestCase):
    def test_agree_wins(self):
        judge = lambda p: json.dumps({"pick": 1 if p.index("STRONG") < p.index("weak") else 2, "why": "x"})
        r = bp.duel("STRONG", "weak", judge)
        self.assertEqual(r.winner, "a")
        self.assertFalse(r.tie)

    def test_position_bias_is_a_tie(self):
        r = bp.duel("A text", "B text", lambda p: '{"pick": 1, "why": "first"}')
        self.assertTrue(r.tie)
        self.assertIsNone(r.decided)
        bp.break_tie(r, "b", "the human editor prefers B's ending")
        self.assertEqual(r.decided, "b")
        with self.assertRaises(ValueError):
            bp.break_tie(bp.duel("STRONG", "weak", lambda p: json.dumps({"pick": 1 if p.index("STRONG") < p.index("weak") else 2})), "b", "x")

    def test_outage_is_not_a_tie(self):
        with self.assertRaises(RuntimeError):
            bp.duel("a", "b", lambda p: "server busy")


class BudgetTest(unittest.TestCase):
    def test_refuses_before_the_call(self):
        with tempfile.TemporaryDirectory() as d:
            b = bp.Budget(Path(d) / "ledger.json", "p", cap=1.0)
            b.record(0.7)
            b.check(0.3)
            with self.assertRaises(bp.BudgetExceeded):
                b.check(0.31)
            self.assertAlmostEqual(b.left(), 0.3)

    def test_route_without_key_is_skipped(self):
        r = bp.Route("x", "http://127.0.0.1:9/none", "BLINDPANEL_TEST_NO_SUCH_KEY", ["m"])
        with self.assertRaises(bp.NoAnswer):
            bp.Chain([r]).ask("hi")


class Checks(unittest.TestCase):
    def test_shock_word(self):
        self.assertEqual(checks.shock_word_early("Declared dead last night, a man sits", ["dead"]), [])
        self.assertTrue(checks.shock_word_early("At sunrise near the top of Everest, a man declared dead", ["dead"]))

    def test_reaction(self):
        good = {"kind": "debate", "line": 9, "beat": "others passed a dying man", "comment_question": "Would you have stopped for him?"}
        self.assertEqual(checks.reaction_beat(good, 11), [])
        self.assertTrue(checks.reaction_beat(dict(good, line=2), 11))
        self.assertTrue(checks.reaction_beat(None, 11))

    def test_new_name_late(self):
        lines = ["A man sits at the edge.", "They pull him back.", "These four stopped.", "Then Hall went home alive."]
        errs = checks.new_names(lines)
        self.assertTrue(any("Hall" in e for e in errs))
        self.assertEqual(checks.new_names(["A man sits.", "He went home alive."]), [])

    def test_closed_ending(self):
        self.assertEqual(checks.closed_ending("He went home alive."), [])
        self.assertTrue(checks.closed_ending("And then, until"))


class Report(unittest.TestCase):
    def test_reasons_required(self):
        self.assertIn("| Story | 9 |", bp.report.rating_table({"Story": {"score": 9, "why": "a", "why_not": "b"}}))
        with self.assertRaises(ValueError):
            bp.report.rating_table({"Story": {"score": 9, "why": "a"}})


if __name__ == "__main__":
    unittest.main()
