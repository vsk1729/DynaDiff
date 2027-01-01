"""Original synthetic shell geometries and analytic separation checks."""
from itertools import combinations
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest

from dynadiff import compare
from dynadiff_connectivity import tree
from dynadiff_penetration import candidates, overlap, triangle_gap
from dynadiff_report import render

EX = Path(__file__).resolve().parents[1]/"examples"/"penetration"
A,B = EX/"base.k",EX/"revised.k"
TRI = ((0,0,0),(5,0,0),(0,5,0))


def panel(z):
    return f"""*KEYWORD
*SECTION_SHELL
1,2
1,1,1,1
*PART
Lower
10,1,30
*PART
Upper
20,1,31
*NODE
1,0,0,0
2,4,0,0
3,0,4,0
4,0,0,{z}
5,4,0,{z}
6,0,4,{z}
*ELEMENT_SHELL
100,10,1,2,3,3
200,20,4,5,6,6
*END
"""


def review(a,b,**kw):
    with TemporaryDirectory() as temp:
        old,new = Path(temp)/"old.k",Path(temp)/"new.k"
        old.write_text(a)
        new.write_text(b)
        return compare(old,new,penetration=True,**kw)["penetration"]


class ShellDistances(unittest.TestCase):
    def test_piercing_without_close_nodes(self):
        other = ((1,1,-1),(1,1,1),(1,2,1))
        self.assertEqual(triangle_gap(TRI,other),0)
        self.assertEqual(triangle_gap(other,TRI),0)

    def test_coplanar_crossing_edges(self):
        other = ((-1,2,0),(6,2,0),(6,3,0))
        self.assertEqual(triangle_gap(TRI,other),0)

    def test_edge_edge_minimum(self):
        a = ((-2,0,0),(2,0,0),(0,-1,-1))
        b = ((0,-2,.25),(0,2,.25),(1,0,2))
        self.assertAlmostEqual(triangle_gap(a,b),.25)
        self.assertAlmostEqual(triangle_gap(b,a),.25)

    def test_separated_coplanar_and_touch(self):
        self.assertAlmostEqual(triangle_gap(TRI,((6,0,0),(7,0,0),(6,1,0))),1)
        self.assertEqual(triangle_gap(TRI,((5,0,0),(7,0,0),(6,1,0))),0)

    def test_tree_matches_brute_force(self):
        rng = Random(27)
        boxes = []
        for i in range(85):
            start = [rng.uniform(0,5) for _ in range(3)]
            boxes.append((tuple((x,x+rng.uniform(.2,2)) for x in start),i))
        expected = [(i,j) for (a,i),(b,j) in combinations(boxes,2) if overlap(a,b)]
        index = tree(boxes)
        self.assertEqual(sorted(candidates(index,index)),expected)


class PenetrationReview(unittest.TestCase):
    def test_example_and_independence(self):
        plain = compare(A,B)
        self.assertNotIn("penetration",plain)
        r = compare(A,B,penetration=True,geometry=True)
        self.assertEqual(plain["changes"],r["changes"])
        p = r["penetration"]
        self.assertEqual(p["counts"],dict(new=2,worsened=1,persistent=1,resolved=1))
        self.assertEqual(p["candidate"]["conflicts"],4)
        self.assertEqual(p["records"][0]["eids"],(103,203))
        self.assertEqual(p["records"][0]["candidate"]["kind"],"intersection/touch")
        self.assertIn('id="penPanel"',render(r,A,B,0))

    def test_limit(self):
        r = compare(A,B,penetration_limit=1)["penetration"]
        self.assertEqual(r["omitted"],4)
        self.assertEqual(sum(r["counts"].values()),5)
        self.assertEqual(r["records"][0]["eids"],(103,203))
        self.assertEqual(len(compare(A,B,penetration_limit=0)["penetration"]["records"]),5)

    def test_threshold_equality_and_fixed_clearance(self):
        self.assertFalse(review(panel(1),panel(1))["records"])
        r = review(panel(1),panel(.8),clearance=.9)["records"][0]
        self.assertEqual(r["status"],"new")
        self.assertAlmostEqual(r["candidate"]["deficit"],.1)
        self.assertFalse(review(panel(.4),panel(.5),clearance=0)["records"])

    def test_unknown_thickness(self):
        raw = panel(.2).replace("*SECTION_SHELL\n1,2\n1,1,1,1\n","")
        r = review(panel(.2),raw)
        self.assertEqual(r["candidate"]["unknown_thickness"],2)
        self.assertEqual(r["counts"],{"unassessed":1})
        self.assertEqual(review(raw,raw,clearance=.3)["counts"],{"persistent":1})

    def test_variable_or_offset_sections(self):
        for fields in ("1,2,1,1","1,1,1,1,-1"):
            p = panel(0).replace("1,1,1,1",fields)
            r = review(p,p)
            self.assertIsNone(r["records"][0]["candidate"]["deficit"])
            self.assertEqual(r["counts"],{"persistent":1})

    def test_element_thickness_override(self):
        p = panel(1.2)
        q = p.replace("200,20,4,5,6,6","*ELEMENT_SHELL_THICKNESS\n200,20,4,5,6,6\n2,2,2,2")
        r = review(p,q)["records"][0]
        self.assertEqual(r["candidate"]["required"],1.5)
        self.assertAlmostEqual(r["candidate"]["deficit"],.3)

    def test_shared_node_and_same_pid(self):
        a = panel(0).replace("200,20","200,10")
        self.assertFalse(review(a,a)["records"])
        self.assertEqual(review(a,a,penetration_self=True)["counts"],{"persistent":1})
        b = a.replace("200,10,4","200,10,1")
        self.assertFalse(review(b,b,penetration_self=True)["records"])
        self.assertEqual(review(panel(0),a)["counts"],{"unassessed":1})

    def test_added_removed_invalid(self):
        a = panel(.2)
        b = a.replace("200,20,4,5,6,6\n","")
        self.assertEqual(review(a,b)["counts"],{"removed":1})
        self.assertEqual(review(b,a)["counts"],{"added":1})
        invalid = a.replace("200,20,4","200,20,99")
        r = review(a,invalid)
        self.assertEqual(r["candidate"]["invalid_examples"],[200])
        self.assertEqual(r["counts"],{"unassessed":1})

    def test_improved(self):
        self.assertEqual(review(panel(.1),panel(.8))["counts"],{"improved":1})

    def test_bad_settings(self):
        for x in (-1,True,float("inf"),float("nan")):
            with self.assertRaises(ValueError):
                compare(A,B,clearance=x)
        for x in (-1,True,1.1):
            with self.assertRaises(ValueError):
                compare(A,B,penetration_limit=x)
