"""Original synthetic shell distances in shared and registered frames."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dynadiff import compare
from dynadiff_report import render

EX = Path(__file__).resolve().parents[1]/"examples"
PANEL = """*KEYWORD
*PART
Panel
10,1,1
*NODE
1,0,0,0
2,2,0,0
3,2,2,0
4,0,2,0
*ELEMENT_SHELL
100,10,1,2,3,4
*END
"""
SPLIT = PANEL.replace("100,10,1,2,3,4","201,10,1,2,3,3\n202,10,1,3,4,4")


def review(a,b,**kwargs):
    with TemporaryDirectory() as tmp:
        before, after = Path(tmp)/"a.k", Path(tmp)/"b.k"
        before.write_text(a)
        after.write_text(b)
        kwargs.setdefault("deviation_pairs", [(10,10)])
        return compare(before,after,**kwargs)["deviation"]["pairs"][0]


class DeviationTests(unittest.TestCase):
    def test_parallel(self):
        shifted = SPLIT.replace(",0\n",",0.75\n")
        pair = review(PANEL,shifted,geometry=True)
        self.assertEqual(pair["mode"],"as supplied")
        for side in pair["directions"]:
            self.assertAlmostEqual(side["maximum"],0.75)
            self.assertAlmostEqual(side["rms"],0.75)
            for c in side["cells"]:
                self.assertEqual(c["gap"],0.75)
                self.assertIn("probe",c)
        self.assertEqual(pair["directions"][0]["cells"][0]["ties"],2)

    def test_zero_gap_remesh(self):
        a,b = review(PANEL,SPLIT)["directions"]
        self.assertEqual([a["maximum"],b["maximum"]],[0,0])
        self.assertEqual([a["count"],b["count"]],[1,2])
        self.assertNotIn("points",b["cells"][0])
        self.assertNotIn("probe",b["cells"][0])

    def test_two_directions(self):
        half = SPLIT.replace("202,10,1,3,4,4\n","")
        a,b = review(PANEL,half)["directions"]
        self.assertAlmostEqual(a["maximum"],2**0.5)
        self.assertEqual(b["maximum"],0)

    def test_peak_and_limit(self):
        other = SPLIT.replace("4,0,2,0","4,0,2,1")
        full = review(PANEL,other)["directions"][1]
        small = review(PANEL,other,preview_limit=1)["directions"][1]
        self.assertEqual(small["omitted"],1)
        self.assertEqual(small["cells"][0]["eid"],202)
        self.assertEqual(small["maximum"],1)
        self.assertAlmostEqual(small["rms"],2**-0.5)
        for key in ("count","rms","peak_eid","maximum"):
            self.assertEqual(full[key],small[key])

    def test_pair_warning(self):
        for invalid in (PANEL.replace("4,0,2,0\n",""), PANEL.replace("100,10","100,12")):
            pair = review(PANEL, invalid)
            self.assertIn("Candidate",pair["warning"])
            self.assertFalse(pair["directions"])

    def test_requires_mode(self):
        with self.assertRaisesRegex(ValueError,"requires"):
            review(PANEL,PANEL,deviation=True,deviation_pairs=())
        for p in ((0,1),(1,),("a",2),None):
            with self.assertRaisesRegex(ValueError,"positive"):
                review(PANEL,PANEL,deviation_pairs=[p])

    def test_ambiguous_excluded(self):
        path = EX/"failure"/"base.k"
        r = compare(path,path,align_parts=.001,deviation=True)
        self.assertEqual(r["deviation"]["pairs"],[])

    def test_auto_transform(self):
        a,b = EX/"alignment"/"base.k",EX/"alignment"/"revised.k"
        plain = compare(a,b,align_parts=.001)
        self.assertNotIn("deviation",plain)
        r = compare(a,b,align_parts=.001,deviation=True,geometry=True)
        self.assertEqual(plain["alignment"],r["alignment"])
        self.assertEqual(plain["changes"],r["changes"])
        self.assertEqual(len(r["deviation"]["pairs"]),2)
        for pair in r["deviation"]["pairs"]:
            for side in pair["directions"]:
                self.assertLess(side["maximum"],1e-12)
        html = render(r,a,b,0)
        self.assertEqual(html.count('id="devCanvas"'),1)

    def test_multiple_pairs_and_duplicate(self):
        a,b = EX/"alignment"/"base.k",EX/"alignment"/"revised.k"
        r = compare(a,b,deviation_pairs=[(10,110),(10,110),(20,120)],preview_limit=1)
        pairs = r["deviation"]["pairs"]
        self.assertEqual(len(pairs),2)
        for j in (0,1):
            self.assertEqual(sum(len(p["directions"][j]["cells"]) for p in pairs),1)

    def test_demo(self):
        a,b = EX/"deviation"/"base.k",EX/"deviation"/"revised.k"
        r = compare(a,b,align_parts=.6,deviation=True)
        pair = r["deviation"]["pairs"][0]
        self.assertEqual(pair["mode"],"remesh candidate")
        old,new = pair["directions"]
        self.assertEqual((old["count"],new["count"]),(40,80))
        self.assertAlmostEqual(new["maximum"],.455114,places=5)
        self.assertAlmostEqual(max(old["maximum"],new["maximum"]),r["alignment"]["records"][0]["maximum"])
        json.dumps(r,allow_nan=False)
