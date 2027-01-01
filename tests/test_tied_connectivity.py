"""Original synthetic MIT geometry for tied candidate review."""
from contextlib import redirect_stdout
from io import StringIO
import json
from math import sqrt
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dynadiff import compare, main
from dynadiff_connectivity import nearest, tree, triangle_distance
from dynadiff_report import render

EX = Path(__file__).resolve().parents[1] / "examples"
A,B = EX/"ties/base.k", EX/"ties/revised.k"
NODES = "*NODE\n1,0,0,0\n2,1,0,0\n3,0,1,0\n4,1,1,1\n5,0,0,3\n"
CONTACT = "*CONTACT_TIED_NODES_TO_SURFACE_ID\n71,Test\n50,60,4,0\n"
SOURCE = "*SET_NODE_LIST\n50\n4\n"
TARGET = "*SET_SEGMENT\n60\n1,2,3,0\n"
WELD = "*CONSTRAINED_SPOTWELD_ID\n1\n4,5,100,100\n"
DECK = NODES + CONTACT + SOURCE + TARGET + WELD


def review(a,b,**options):
    with TemporaryDirectory() as folder:
        paths = [Path(folder)/n for n in ("a.k","b.k")]
        for path, data in zip(paths,(a,b)):
            path.write_text("*KEYWORD\n"+data+"*END\n",encoding="utf8")
        return compare(*paths,connectivity=True,**options)["connectivity"]


class ConnectivityTests(unittest.TestCase):
    def test_example(self):
        plain = compare(A,B)
        self.assertNotIn("connectivity",plain)
        result = compare(A,B,tie_gap=.5,risk=True)
        self.assertEqual(result["changes"],plain["changes"])
        self.assertEqual(result["risk"], compare(A,B,risk=True)["risk"])
        r = json.loads(json.dumps(result["connectivity"],allow_nan=False))
        self.assertEqual(r["counts"],dict(modified=2,removed=1))
        self.assertEqual(r["candidate"]["over_limit"],1)
        self.assertEqual(r["baseline"]["weld_nodes"],3)
        rows = {x["id"]:x for x in r["endpoints"]["records"]}
        self.assertEqual(rows[202]["status"],"lost all candidates")
        self.assertEqual(rows[201]["status"],"outside gap limit")
        self.assertEqual(rows[203]["candidate"]["pids"],[30])
        self.assertIn('id="tiePanel"',render(result,A,B,0))
        self.assertNotIn('id="tiePanel"',render(plain,A,B,0))

    def test_triangle(self):
        tri = [(0,0,0),(1,0,0),(0,1,0)]
        for point,gap in [((0.2,0.2,-2),2),((1,1,1),sqrt(1.5)),((-1,-1,0),sqrt(2))]:
            for vertices in (tri,tri[::-1]):
                self.assertAlmostEqual(triangle_distance(point,*vertices),gap)

    def test_index(self):
        faces = []
        for i in range(32):
            points = ((0,0,i),(1,0,i),(0,1,i))
            faces.append((((0,1),(0,1),(i,i)),points,i+1,i+1,(1,2,3)))
        idx = tree(faces)
        for z in (-1,4.5,17.31,31,100):
            p = (.25,.25,z)
            hit = nearest(idx,p)
            self.assertAlmostEqual(hit["gap"],min(triangle_distance(p,*f[1]) for f in faces))
            self.assertEqual(hit["matches"],2 if z==4.5 else 1)

    def test_segment(self):
        r = review(DECK,DECK,tie_gap=1)
        row, = r["records"]
        self.assertEqual(row["status"],"unchanged")
        self.assertAlmostEqual(row["candidate"]["gap"],sqrt(1.5))
        self.assertIsNone(row["candidate"]["eid"])
        self.assertEqual(row["candidate"]["welds"][0]["id"],1)
        self.assertFalse(r["endpoints"]["records"])

    def test_no_threshold(self):
        r = review(DECK,DECK)
        self.assertIsNone(r["candidate"]["over_limit"])
        self.assertFalse(r["records"])
        self.assertFalse(review(DECK,DECK,tie_gap=sqrt(1.5))["records"])

    def test_invalid_surface_does_not_report_loss(self):
        for b in [DECK.replace(TARGET,""),DECK.replace(SOURCE,""),
                  DECK.replace("1,2,3,0","1,2,2,0"),DECK.replace("50,60,4,0","50,60,4,0,1"),
                  DECK.replace("1,2,3,0","1,2,88,0")]:
            r = review(DECK,b)
            self.assertEqual(r["counts"],{"unresolved":1})
            self.assertTrue(r["contacts"][0]["candidate"]["warnings"])
            self.assertEqual(r["endpoints"]["records"][0]["status"],"coverage incomplete")

    def test_alternative_tie(self):
        second = CONTACT.replace("71,Test","72,Other")
        r = review(DECK+second, DECK.replace(CONTACT,"")+second)
        row, = r["endpoints"]["records"]
        self.assertEqual(row["status"],"evidence changed")
        self.assertEqual(row["candidate"]["ties"],1)

    def test_direct_host_preserved(self):
        mesh = "*ELEMENT_SHELL\n22,99,2,3,4,4\n"
        r = review(DECK+mesh,DECK.replace(CONTACT,"")+mesh)
        row, = r["endpoints"]["records"]
        self.assertEqual(row["candidate"]["hosts"],[99])
        self.assertEqual(row["status"],"evidence changed")

    def test_pid_and_ambiguous(self):
        data = NODES + CONTACT.replace("60,4,0","60,4,3") + SOURCE + (
            "*PART\nTarget\n60,1,1\n*ELEMENT_SHELL\n12,60,1,2,3,3\n13,60,1,2,3,3\n")
        r = review(data,data)
        self.assertEqual(r["candidate"]["ambiguous"],1)
        self.assertEqual(r["records"][0]["baseline"]["eid"],12)

    def test_weld_part_selection(self):
        data = NODES + CONTACT.replace("50,60,4,0","50,60,3,0").replace("TIED_NODES_TO_SURFACE","SPOTWELD") + TARGET + (
            "*PART\nConnector\n50,2,3\n*SECTION_BEAM\n2,9\n*MAT_100\n3,1,2\n*ELEMENT_BEAM\n10,50,4,5\n")
        self.assertEqual(review(data,data)["baseline"]["weld_nodes"],2)

    def test_limits(self):
        small = compare(A,B,tie_gap=.5,connectivity_limit=1)["connectivity"]
        full = compare(A,B,tie_gap=.5,connectivity_limit=0)["connectivity"]
        for x,y in [(small,full),(small["endpoints"],full["endpoints"])]:
            self.assertEqual(x["counts"],y["counts"])
            self.assertEqual(len(x["records"]),1)
            self.assertEqual(len(y["records"]),3)
        for options in (dict(tie_gap=-1),dict(tie_gap=float("nan")),dict(connectivity_limit=-1)):
            with self.assertRaises(ValueError):
                review(DECK,DECK,**options)

    def test_cli(self):
        out = StringIO()
        with redirect_stdout(out):
            self.assertEqual(main([str(A),str(B),"--tie-gap","0.5","--json","--strict"]),1)
        self.assertEqual(json.loads(out.getvalue())["connectivity"]["details"],3)

    def test_existing_examples(self):
        for base in EX.glob("*/base.k"):
            revised = base.with_name("revised.k")
            if revised.exists():
                with self.subTest(folder=base.parent.name):
                    json.dumps(compare(base,revised,connectivity=True)["connectivity"],allow_nan=False)
