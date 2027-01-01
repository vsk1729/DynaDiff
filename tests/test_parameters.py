"""Original synthetic MIT fixtures for numeric parameter resolution."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dynadiff import compare, main
from dynadiff_report import render

EX = Path(__file__).resolve().parents[1] / "examples"
A,B = EX / "parameters/base.k", EX / "parameters/revised.k"


class ParameterTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def review(self, a, b=None, **files):
        for name, text in {"a.k":a, "b.k":a if b is None else b, **files}.items():
            (self.root / name).write_text(text, encoding="utf8")
        return compare(self.root/"a.k", self.root/"b.k", parameters=True)

    def test_fixture(self):
        plain = compare(A,B)
        self.assertNotIn("parameters", plain)
        self.assertEqual(len(plain["changes"]), 2)
        r = compare(A,B,parameters=True,includes=True,risk=True,loads=True,
                    mass_units="tonne-mm",impact=True)
        self.assertEqual(r["parameters"]["counts"], dict(unchanged=2, modified=2, indirect=3))
        self.assertEqual(len(r["changes"]), 8)
        self.assertFalse(any(r["skipped"].values()))
        self.assertEqual(r["risk"]["areas"]["Thickness"],80)
        self.assertAlmostEqual(r["mass"]["delta"]["mass_percent"],-100/6)
        self.assertEqual(r["loads"]["records"][0]["curves"]["lcid"]["peak"]["delta"], -80)
        rows = {x["key"]:x for x in r["parameters"]["records"]}
        self.assertEqual(rows["THICK"]["candidate"]["uses"],4)
        self.assertEqual(rows["THICK"]["candidate"]["inputs"],["GAUGE","FACTOR"])
        self.assertEqual(rows["patch.k::PEAK"]["baseline"]["value"],400)
        self.assertIn('id="paramPanel"', render(r,A,B,0))
        json.dumps(r, allow_nan=False)

    def test_scope(self):
        a = "*PARAMETER\nRx,1\n*INCLUDE\nchild.k\n*NODE\n3,&x,&z,0\n"
        files = {"child.k":"*PARAMETER_LOCAL\nRx,2\n*INCLUDE\nsub.k\n*PARAMETER\nRz,3\n",
                 "sub.k":"*NODE\n2,&x,0,0\n"}
        result = self.review(a,"*NODE\n2,2,0,0\n3,1,3,0\n",**files)
        self.assertFalse([c for c in result["changes"] if c["kind"]=="NODE"])
        with self.assertRaisesRegex(ValueError, "undefined"):
            self.review("*INCLUDE\nchild.k\n*NODE\n3,&x,0,0\n", **files)

    def test_math_and_aliases(self):
        a = ("*PARAMETER\nR Base,3.,Ryield,4,Iid,2\n*PARAMETER_EXPRESSION\n"
             "Rdiag,sqrt(&base**2+Yield**2)\nRtwice,2D0*DIAG\n"
             "*NODE\n&id,-&Diag,<max(twice,3)>,<abs(-5)>\n")
        r = self.review(a,"*NODE\n2,-5,10,5\n")
        self.assertFalse([x for x in r["changes"] if x["kind"]=="NODE"])

    def test_fixed_width(self):
        a = ("*PARAMETER\n" + f"{'Rx':>10}{'2.5':>10}{'Ii':>10}{1:>10}\n" +
             "*PARAMETER_EXPRESSION\n" + f"{'Ry':<10}x*2\n" +
             "*NODE\n" + f"{'&i':>8}{'&x':>16}{'-&y':>16}{0:>16}\n")
        r = self.review(a, "*NODE\n1,2.5,-5,0\n")
        self.assertFalse([x for x in r["changes"] if x["kind"]=="NODE"])

    def test_mutable(self):
        a = ("*PARAMETER_MUTABLE\nRx,1\n*NODE\n1,&x,0,0\n"
             "*PARAMETER_MUTABLE\nRx,2\n*NODE\n2,&x,0,0\n")
        r = self.review(a,"*NODE\n1,1,0,0\n2,2,0,0\n")
        self.assertFalse([x for x in r["changes"] if x["kind"]=="NODE"])
        self.assertEqual([x["key"] for x in r["parameters"]["records"]],["X","X #2"])

    def test_formula_change_same_result(self):
        a = "*PARAMETER_EXPRESSION\nRx,2*3\n*NODE\n1,&x,0,0\n"
        row, = self.review(a,a.replace("2*3","4+2"))["changes"]
        self.assertEqual(row["fields"],{"expression":["2*3","4+2"]})

    def test_title_and_comment(self):
        a = "*PARAMETER\nIi,5\n*PART\nR&D <rail>\n&i,1,2 $ &missing\n"
        r = self.review(a,a.replace("&i","5"))
        self.assertEqual(r["changes"],[])

    def test_unsupported(self):
        for line in ["*PARAMETER\nRfoo,1,Rfoo,2","*PARAMETER\nCname,text",
                     "*PARAMETER\nIi,1.2","*PARAMETER_EXPRESSION\nRa,b+1\nRb,a+1",
                     "*NODE\n1,&missing,0,0","*INCLUDE\n&path.k"]:
            with self.subTest(line=line), self.assertRaisesRegex(ValueError,"a.k"):
                self.review(line+"\n")

    def test_invalid_expressions(self):
        for expr in ["1/0","1e999","sqrt(-1)","2**9999999","sin()","open(1)",
                     "__import__(1)","(2).real","x[0]","1//2","1+"*300+"1"]:
            with self.subTest(expr=expr), self.assertRaises(ValueError):
                self.review("*PARAMETER_EXPRESSION\nRx,"+expr+"\n")

    def test_bounded_examples(self):
        a = "*PARAMETER_NOECHO\nRx,1\n*NODE\n"+"".join(f"{i},&x,0,0\n" for i in range(1,12))
        row, = self.review(a)["parameters"]["records"]
        self.assertEqual(row["baseline"]["uses"],11)
        self.assertEqual(len(row["baseline"]["examples"]),5)

    def test_cli(self):
        out = StringIO()
        with redirect_stdout(out):
            self.assertEqual(main([str(A),str(B),"--parameters","--strict","--json"]),1)
        self.assertEqual(json.loads(out.getvalue())["parameters"]["counts"]["indirect"],3)
        bad = self.root/"bad.k"
        bad.write_text("*NODE\n1,&unknown,0,0\n",encoding="utf8")
        with redirect_stderr(StringIO()),self.assertRaises(SystemExit) as err:
            main([str(bad),str(A),"--parameters"])
        self.assertEqual(err.exception.code,2)
