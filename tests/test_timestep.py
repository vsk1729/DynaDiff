"""Original synthetic input fragments and analytical membrane-wave checks."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dynadiff import compare
from dynadiff_report import render

EX = Path(__file__).resolve().parents[1]/"examples/timestep"
A, B = EX/"base.k", EX/"revised.k"
# c=10, L=3, raw step=0.3
PATCH = """*NODE
1,0,0,0
2,4,0,0
3,4,3,0
4,0,3,0
*PART
Patch
10,1,30
*SECTION_SHELL
1,16
1,1,1,1
*MAT_001
30,1,100,0
*ELEMENT_SHELL
101,10,1,2,3,4
"""


def control(dt, factor=.8, method=0, extra=""):
    return f"*CONTROL_TIMESTEP\n0,{factor},{method},0,{dt},0,0,0\n"+extra


def screen(a,b):
    with TemporaryDirectory() as folder:
        paths = [Path(folder)/n for n in ("a.k","b.k")]
        for path, text in zip(paths,(a,b)):
            path.write_text("*KEYWORD\n"+text+"*END\n", encoding="utf8")
        return compare(*paths,timestep=True)["timestep"]


class Timestep(unittest.TestCase):
    def test_fixture(self):
        result = compare(A,B,timestep=True)
        json.dumps(result, allow_nan=False)
        t = result.pop("timestep")
        self.assertEqual(result,compare(A,B))
        self.assertEqual(t["baseline"]["minimum"]["eid"],101)
        self.assertEqual(t["candidate"]["minimum"]["eid"],102)
        self.assertAlmostEqual(t["minimum_change_pct"],-40)
        self.assertEqual(t["candidate"]["below"],1)
        r = t["rankings"]["newly_below"][0]
        self.assertAlmostEqual(r["change_pct"],-62.5)
        self.assertAlmostEqual(r["candidate"]["density_ratio"],25/9)
        self.assertAlmostEqual(t["candidate"]["parts"]["20"]["minimum"],5.4e-7,places=14)
        self.assertAlmostEqual(t["candidate"]["controls"]["target"],9e-7,places=14)
        self.assertEqual(t["candidate"]["evaluated"],3)

    def test_tssfac_and_diagonal(self):
        r = screen(PATCH, PATCH+control(0,method=1))
        x,y = [r[k]["minimum"] for k in ("baseline","candidate")]
        self.assertAlmostEqual(x["raw"],.3)
        self.assertAlmostEqual(x["step"],.27)
        self.assertAlmostEqual(y["length"],12/5)
        self.assertAlmostEqual(y["step"],.192)
        self.assertTrue(r["baseline"]["controls"]["warnings"])

    def test_triangle_altitude(self):
        tri = PATCH.replace("1,2,3,4","1,2,3,3")
        t = screen(tri,tri+control(0,method=1))
        for name in ("baseline","candidate"):
            self.assertAlmostEqual(t[name]["minimum"]["length"],2.4)

    def test_control_only_scaling(self):
        t = screen(PATCH+control(-.3),PATCH+control(-.6))
        self.assertEqual(t["baseline"]["below"],0)
        self.assertEqual(t["counts"]["newly_below"],1)
        self.assertEqual(t["counts"]["reductions"],0)
        self.assertAlmostEqual(t["candidate"]["minimum"]["density_ratio"],4)

    def test_material_edit(self):
        for kind in ("MAT_001","MAT_003","MAT_024","MAT_123"):
            a = PATCH.replace("MAT_001",kind)
            t = screen(a, a.replace("30,1,100,0","30,1,400,0"))
            self.assertAlmostEqual(t["minimum_change_pct"],-50)

    def test_unresolved_or_positive_scaling(self):
        for card in (control(.4),control(-.4,extra="0,0,1\n"),control(-.4,extra="0.5,0,0\n")):
            t = screen(PATCH,PATCH+card)
            self.assertIsNone(t["candidate"]["below"])
            self.assertIsNone(t["counts"]["newly_below"])
            self.assertIsNone(t["candidate"]["controls"]["target"])
            self.assertIsNotNone(t["candidate"]["minimum"])

    def test_unsupported_controls(self):
        for data in (control(0,method=3), control(0,factor=-1), control(0)*2):
            r = screen(PATCH,PATCH+data)
            self.assertIsNone(r["candidate"]["minimum"])
            self.assertTrue(r["candidate"]["controls"]["warnings"])
            self.assertIsNone(r["minimum_change_pct"])

    def test_exclusions(self):
        for invalid in (PATCH.replace("1,2,3,4","1,2,3,99"),PATCH.replace("1,2,3,4","1,1,3,4"),
                        PATCH.replace("1,16","1,12"),PATCH.replace("1,100,0","1,100,0.5"),
                        PATCH.replace("1,100,0","0,100,0"),PATCH.replace("MAT_001","MAT_020"),
                        PATCH+"*MAT_024\n30,1,100,0\n"):
            r = screen(PATCH,invalid)
            self.assertEqual(r["candidate"]["evaluated"],0)
            self.assertEqual(sum(r["candidate"]["issues"].values()),1)
            self.assertEqual(r["rankings"]["baseline"][0]["status"],"unassessed")

    def test_added_removed(self):
        b=PATCH.replace("101,10","102,10")+control(-.6)
        r=screen(PATCH,b)
        self.assertEqual(r["candidate"]["below"],1)
        self.assertEqual(r["counts"]["newly_below"],0)
        self.assertEqual(r["rankings"]["candidate"][0]["status"],"added")
        self.assertEqual(r["rankings"]["baseline"][0]["status"],"removed")

    def test_limits_and_combined_report(self):
        result = compare(A,B,geometry=True,quality=True,impact=True,preview_limit=1,timestep_limit=1)
        r = result["timestep"]
        self.assertEqual(r["counts"]["candidate"],3)
        self.assertEqual(len(r["rankings"]["candidate"]),1)
        self.assertIn('id="stepPanel"',render(result,A,B,0))
        self.assertEqual(len(compare(A,B,timestep_limit=0)["timestep"]["rankings"]["baseline"]),3)
        with self.assertRaises(ValueError):
            compare(A,B,timestep_limit=-1)

    def test_tie_break_and_initial_only(self):
        a = PATCH+"100,10,1,2,3,4\n"
        r = screen(a,a+control(-.5).replace(",0,0,0\n",",0,0,1\n"))
        self.assertEqual(r["candidate"]["minimum"]["eid"],100)
        self.assertEqual(r["candidate"]["controls"]["mode"],"initial only")
