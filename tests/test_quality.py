"""Analytical shapes and original MIT comparison fragments."""
import json
from math import sqrt
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dynadiff import compare
from dynadiff_quality import metrics
from dynadiff_report import render

EX = Path(__file__).resolve().parents[1]/"examples/quality"
A, B = EX/"base.k", EX/"revised.k"
NODES = "*NODE\n1,0,0,0\n2,1,0,0\n3,1,1,0\n4,0,1,0\n"
SHELL = "*ELEMENT_SHELL\n101,10,1,2,3,4\n"
SQUARE = NODES+SHELL


def review(a, b, **kwargs):
    with TemporaryDirectory() as folder:
        paths = [Path(folder)/name for name in ("a.k","b.k")]
        for path, data in zip(paths, (a,b)):
            path.write_text("*KEYWORD\n"+data+"*END\n", encoding="utf8")
        return compare(*paths, quality=True, **kwargs)["quality"]


class Quality(unittest.TestCase):
    def test_rectangle(self):
        v, error = metrics([(0,0,0),(8,0,0),(8,2,0),(0,2,0)])
        self.assertIsNone(error)
        self.assertEqual(v, dict(aspect=4, min_edge=2, skew=0, warpage=0))

    def test_triangle(self):
        v, _ = metrics([(0,0,0),(1,0,0),(.5,sqrt(3)/2,0)])
        self.assertIsNone(v["warpage"])
        self.assertEqual(v["skew"], 0)
        right, _ = metrics([(0,0,0),(1,0,0),(0,1,0)])
        self.assertAlmostEqual(right["skew"], 30)
        self.assertAlmostEqual(right["aspect"], sqrt(2))

    def test_warp_both_diagonals_winding_and_scale(self):
        points = [(0,0,0),(1,0,0),(1,1,1),(0,1,0)]
        for order in (points, points[1:]+points[:1], points[::-1]):
            for scale in (1.,1e-90,1e90):
                v, _ = metrics([[scale*x for x in p] for p in order])
                self.assertAlmostEqual(v["warpage"], 60)
                self.assertAlmostEqual(v["skew"], 30)
                self.assertAlmostEqual(v["aspect"], sqrt(2))

    def test_node_only_changes_independent_of_preview_and_tol(self):
        result = compare(A,B,quality_limits={"min_edge":2},geometry=True,preview_limit=1,tol=100)
        json.dumps(result, allow_nan=False)
        self.assertFalse(result["changes"])
        q = result["quality"]
        self.assertEqual(q["counts"], {"new failure":2,"resolved":1,"degraded":1,"unchanged":1})
        self.assertEqual(q["parts"]["10"]["new failure"], 2)
        self.assertEqual(q["baseline"]["worst"]["aspect"]["eid"],104)
        self.assertEqual(q["candidate"]["worst"]["aspect"]["eid"],102)
        self.assertEqual(q["records"][1]["new_checks"], ["aspect","min_edge"])
        self.assertEqual(q["records"][1]["delta"]["min_edge"],-9)
        self.assertIn('id="qualityPanel"', render(result,A,B,100))

    def test_optional_and_limited(self):
        original = compare(A,B)
        self.assertNotIn("quality",original)
        result = compare(A,B,quality=True,quality_limit=1)
        q = result.pop("quality")
        self.assertEqual(original,result)
        self.assertEqual(q["omitted"],3)
        self.assertEqual(q["records"][0]["eid"],101)
        self.assertEqual(q["candidate"]["failed"],2)
        self.assertEqual(compare(A,B,quality_limit=0)["quality"]["omitted"],0)

    def test_limit_equality_and_persistent(self):
        q = review(SQUARE,SQUARE,quality_limits=dict(min_edge=1,aspect=1,skew=0,warpage=0))
        self.assertEqual(q["counts"],{"unchanged":1})
        q = review(SQUARE,SQUARE,quality_limits=dict(min_edge=1.1))
        self.assertEqual(q["counts"],{"persistent":1})

    def test_missing_higher_order(self):
        for suffix in ("1,2,3,99","1,2,3,4,5"):
            q = review(SQUARE,SQUARE.replace("1,2,3,4",suffix))
            self.assertEqual(q["candidate"]["unassessed"],1)
            self.assertEqual(q["records"][0]["status"],"unassessed")
            self.assertEqual(q["candidate"]["failed"],0)

    def test_invalid_shapes(self):
        for change in (SHELL.replace("1,2,3,4","1,2,4,3"),SHELL.replace("1,2","1,1")):
            row = review(SQUARE,NODES+change)["records"][0]
            self.assertEqual(row["new_checks"],["geometry"])
            self.assertIsNone(row["candidate"]["values"])
        self.assertIsNone(metrics([(0,0,0),(1,0,0),(2,0,0)])[0])
        self.assertIsNone(metrics([(0,0,0),(1,0,0),(.2,.2,0),(0,1,0)])[0])

    def test_triangle_representations_and_thickness(self):
        for end in ("",",0",",3"):
            data = NODES+"*ELEMENT_SHELL_THICKNESS\n1,1,1,2,3"+end+"\n1,1,1,1\n"
            q = review(data,data)
            self.assertNotIn("warpage",q["candidate"]["worst"])
            self.assertEqual(q["candidate"]["total"],1)

    def test_added_removed_and_repair(self):
        bad = SQUARE.replace("1,2,3,4","1,1,3,4")
        self.assertEqual(review(NODES,bad)["counts"],{"added failing":1})
        self.assertEqual(review(bad,NODES)["counts"],{"removed":1})
        self.assertEqual(review(bad,SQUARE)["counts"],{"resolved":1})
        self.assertEqual(review(NODES,SQUARE)["counts"],{"added":1})

    def test_invalid_limits(self):
        for k,v in [("aspect",0),("warpage",181),("skew",float("nan")),("min_edge",-1),("unknown",2)]:
            with self.assertRaises(ValueError):
                compare(A,B,quality_limits={k:v})
        with self.assertRaises(ValueError):
            compare(A,B,quality_limit=-1)
