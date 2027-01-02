"""Analytic tests using generated signals and original MIT fixtures."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
from math import sqrt
from pathlib import Path
import unittest

from dynadiff import main
from dynadiff_histories import compare_histories, metrics
from dynadiff_results import compare_channel
from dynadiff_similarity import score_channel, options


def compare(a, b, corridor=10, limit=None):
    series = [list(enumerate(x)) for x in (a,b)]
    pair = compare_channel(*series, series, ("old","new"))
    peaks = [metrics(p, *pair["overlap"], False) for p in series]
    summary = {k:[x,y,y-x] for k,(x,y) in zip(("peak","time"), zip(*peaks))}
    return score_channel(series,pair,summary,options(True,corridor,limit))


class SimilarityTests(unittest.TestCase):
    def test_delay_and_gain(self):
        a = [0]*5 + [-1,-4,-3,-1] + [0]*12
        b = [0,0]+[2*x for x in a[:-2]]
        s = compare(a,b)
        self.assertEqual(s["lag"],2)
        self.assertEqual(compare(b,a)["lag"],-2)
        self.assertAlmostEqual(s["best_correlation"],1)
        self.assertLess(s["correlation"],1)
        self.assertEqual(s["peak_magnitude_error"],4)
        self.assertEqual(s["peak_time_error"],2)
        self.assertGreater(s["nrmse"],0)
        self.assertEqual(compare(a,b,limit=0)["lag"],0)
        self.assertEqual(compare(a,b,limit=100)["lag_limit"],5)

    def test_analytic_ramp(self):
        s = compare([1,1,1],[0,1,2],corridor=25)
        self.assertAlmostEqual(s["inside_percent"],25)
        self.assertAlmostEqual(s["nrmse"],sqrt(1/3))
        self.assertIsNone(s["correlation"])
        self.assertIsNone(s["lag"])

    def test_zero_and_sparse(self):
        s = compare([0]*4,[0]*4)
        self.assertIsNone(s["nrmse"])
        self.assertIsNone(s["peak_time_error"])
        self.assertEqual(s["inside_percent"],100)
        self.assertEqual(compare([0]*3,[1]*3)["inside_percent"],0)
        self.assertIsNone(compare([1,2],[2,3])["correlation"])
        self.assertIsNone(compare([1],[1]))

    def test_ties_and_sign(self):
        a = list(range(30))
        self.assertEqual(compare(a,a,corridor=0)["inside_percent"],100)
        self.assertEqual(compare(a,a)["lag"],0)
        self.assertAlmostEqual(compare(a,a[::-1])["correlation"],-1)

    def test_unequal_sampling_and_limits(self):
        folder = Path(__file__).resolve().parents[1]/"examples"/"histories"
        r = compare_histories(folder/"base",folder/"revised",limit=1,similarity=True)
        self.assertNotIn("curves",r["rows"][-1])
        for row in r["rows"]:
            s = row["similarity"]["X"]
            self.assertEqual(s["step"],4)
            self.assertEqual(s["lag"],4)
            self.assertAlmostEqual(s["best_correlation"],1)
            self.assertEqual(s["peak_time_error"],4)

    def test_cli(self):
        folder = Path(__file__).resolve().parents[1]/"examples"/"histories"
        f = str(folder/"base"/"rcforc")
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(main(["--histories",f,f,"--similarity","--corridor","5","--json"]),0)
        r = json.loads(out.getvalue())["histories"]
        self.assertEqual(r["similarity"]["corridor_percent"],5)
        self.assertEqual(r["rows"][0]["similarity"]["X"]["nrmse"],0)
        for args in (["--similarity"],["--histories",f,f,"--corridor","10"],
                     ["--histories",f,f,"--similarity","--max-lag","-1"],
                     ["--histories",f,f,"--similarity","--corridor","nan"]):
            with self.assertRaises(SystemExit), redirect_stderr(StringIO()):
                main(args)
