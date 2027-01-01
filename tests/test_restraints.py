"""Original synthetic MIT comparison fragments. No occupant model data."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dynadiff import compare, main
from dynadiff_report import render

EX = Path(__file__).resolve().parents[1] / "examples"
A,B = EX/"restraints/base.k", EX/"restraints/revised.k"
NODES = "*NODE\n1,0,0,0\n2,3,4,0\n3,10,0,0\n"
BELT = "*ELEMENT_SEATBELT\n501,10,1,2,0,20\n"
BAG = "*AIRBAG_LOAD_CURVE_ID\n12,Test\n20,1,0,1,1\n0,90\n"
LINE = "*DEFINE_CURVE\n90\n0,0\n1,3\n"


def review(a,b,**kwargs):
    with TemporaryDirectory() as folder:
        paths = [Path(folder) / n for n in ("a.k","b.k")]
        for path, data in zip(paths,(a,b)):
            path.write_text("*KEYWORD\n"+data+"*END\n", encoding="utf8")
        return compare(*paths,restraints=True,**kwargs)["restraints"]["records"]


class RestraintTests(unittest.TestCase):
    def test_fixture(self):
        plain = compare(A,B)
        self.assertNotIn("restraints", plain)
        result = compare(A,B, dummy_sets=[40], risk=True, includes=True)
        self.assertEqual(plain["changes"],result["changes"])
        r = json.loads(json.dumps(result["restraints"],allow_nan=False))
        self.assertEqual(r["counts"],dict(indirect=4,modified=1,unchanged=1))
        rows = {row["id"]:row for row in r["records"]}
        self.assertEqual(rows[40]["largest"],[dict(nid=2,delta=[3,4,0],distance=5)])
        self.assertEqual(rows[61]["curves"]["lcid"]["peak"]["delta"],20)
        self.assertAlmostEqual(rows[501]["chord"]["delta"],103.07764064-100)
        self.assertEqual(rows[21]["fields"]["time"],[.012,.009])
        self.assertIn("node 2", rows[71]["evidence"][0])
        self.assertIn('id="restPanel"', render(result,A,B,0))
        self.assertNotIn('id="restPanel"', render(plain,A,B,0))

    def test_same(self):
        r = compare(A,A, restraints=True)["restraints"]
        self.assertEqual(r["records"],[])
        self.assertTrue(any("--dummy-set" in s for s in r["scope"]))

    def test_tolerance(self):
        a = NODES+BELT+"*SET_NODE_LIST\n6\n1,2\n"
        row, = review(a,a.replace("3,4","3.01,4"),tol=.02,dummy_sets=[6,6])
        self.assertEqual(row["moved"],0)
        self.assertEqual(row["status"],"unchanged")

    def test_membership(self):
        a = NODES+"*SET_NODE_LIST\n6\n1,2\n"
        b = NODES+"*SET_NODE_LIST_GENERATE\n6\n2,3\n"
        row, = review(a,b,dummy_sets=[6])
        self.assertEqual(row["members"]["lost_examples"],[1])
        self.assertEqual(row["members"]["gained_examples"],[3])
        self.assertEqual(row["moved"],0)

    def test_missing_and_ambiguous(self):
        a = NODES+"*SET_NODE_LIST\n6\n1,99\n"
        for b in [NODES,a+"*SET_NODE_LIST\n6\n2,3\n",NODES+"*SET_NODE_LIST_GENERATE\n6\n1,500000\n"]:
            row, = review(a,b,dummy_sets=[6])
            self.assertEqual(row["status"],"unresolved")
            self.assertNotIn("moved",row)
        row, = review(a,a,dummy_sets=[6])
        self.assertIn("99",row["warnings"][0])
        with self.assertRaises(ValueError):
            review(a,a,dummy_sets=[0])

    def test_belt_rewire(self):
        row, = review(NODES+BELT,NODES+BELT.replace(",2,0,20",",3,0,22"))
        self.assertEqual(row["fields"]["slen"],[20,22])
        self.assertEqual(row["chord"],dict(baseline=5,candidate=10,delta=5))
        self.assertFalse(row["evidence"])

    def test_missing_endpoint(self):
        row, = review(NODES+BELT,NODES+BELT.replace(",2,0,20",",8,0,20"))
        self.assertIsNone(row["chord"]["delta"])
        self.assertIn("node 8",row["warnings"][0])

    def test_retractor_and_slipring(self):
        a = (NODES+BELT.replace(",0,20",",14,20")+"*ELEMENT_SEATBELT_RETRACTOR\n14,1,501\n0.01,0,90\n"
             "*ELEMENT_SEATBELT_SLIPRING\n18,501,999,0.1,1\n"+LINE)
        rows = review(a,a.replace("0.01","0.02").replace("1,3\n","1,4\n"))
        by = {r["id"]:r for r in rows}
        self.assertEqual(by[501]["status"],"indirect")
        self.assertIn("RETRACTOR 14",by[501]["evidence"][0])
        self.assertEqual(by[14]["curves"]["llcid"]["peak"]["delta"],1)
        self.assertIn("999",by[18]["warnings"][0])

    def test_invalid_curves(self):
        for b in ["",LINE.replace("0,0\n1,3","4,4\n5,5"),LINE.replace("1,3","0,3")]:
            row, = review(BAG+LINE,BAG+b)
            self.assertTrue(row["warnings"])
            self.assertIsNone(row["curves"]["lcid"]["peak"])

    def test_airbag_options(self):
        row, = review(BAG+LINE,BAG.replace("20,1,0,1,1","20,1,0,1,2")+LINE)
        self.assertEqual(row["fields"]["psca"],[1,2])
        row, = review(NODES,NODES+BAG+LINE)
        self.assertEqual(row["status"],"added")

    def test_fallback(self):
        row, = review("*AIRBAG_UNKNOWN\n10\n","*AIRBAG_UNKNOWN\n11\n")
        self.assertIn("Text-only",row["warnings"][0])
        self.assertFalse(row["curves"])

    def test_cli(self):
        out = StringIO()
        with redirect_stdout(out):
            self.assertEqual(main([str(A),str(B),"--strict","--dummy-set","40","--json"]),1)
        self.assertEqual(json.loads(out.getvalue())["restraints"]["counts"]["indirect"],4)

    def test_examples(self):
        for base in EX.glob("*/base.k"):
            revised = base.with_name("revised.k")
            if revised.exists():
                with self.subTest(folder=base.parent.name):
                    json.dumps(compare(base,revised,restraints=True)["restraints"],allow_nan=False)
