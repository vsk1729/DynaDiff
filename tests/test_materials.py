"""Original synthetic MIT input fragments."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dynadiff import compare
from dynadiff_report import render

EX = Path(__file__).resolve().parents[1] / "examples/materials"
MAT = "*MAT_024\n30,1,100,0.3\n0,0,80\n"
LINE = "*DEFINE_CURVE\n80\n0,0\n2,2\n"


def review(a, b):
    with TemporaryDirectory() as folder:
        paths = [Path(folder) / n for n in ("a.k", "b.k")]
        for path, text in zip(paths, (a, b)):
            path.write_text("*KEYWORD\n" + text + "*END\n", encoding="utf8")
        return compare(*paths, materials=True)["materials"][0]


class MaterialTests(unittest.TestCase):
    def test_fixture_and_opt_in(self):
        a, b = EX/"base.k", EX/"revised.k"
        original = compare(a, b)
        self.assertNotIn("materials", original)
        result = compare(a, b, materials=True)
        json.dumps(result, allow_nan=False)
        self.assertIn('id="matPanel"', render(result, a, b, 0))
        steel, bracket = result.pop("materials")
        self.assertEqual(original, result)
        self.assertEqual(steel["parts"], [[10], [10]])
        self.assertAlmostEqual(steel["properties"]["fail"]["delta"], .03)
        self.assertIsNone(steel["properties"]["lcss"]["delta"])
        self.assertEqual(steel["curves"]["lcss"]["peak"]["delta"], 30)
        self.assertEqual(bracket["curves"]["lcss"]["peak"]["delta"], 25)

    def test_curve_only_and_clipped_domain(self):
        item = review(MAT+LINE, MAT+"*DEFINE_CURVE\n80\n1,1\n1.5,-2\n2,2\n3,100\n")
        self.assertTrue(item["changed"])
        pair = item["curves"]["lcss"]
        self.assertEqual(pair["overlap"], [1, 2])
        self.assertEqual(pair["peak"], {"delta": -3.5, "absolute": 3.5, "x": 1.5})

    def test_scale_after_offset(self):
        data = MAT+"*DEFINE_CURVE\n80,0,2,3,1,-1\n0,1\n1,2\n"
        pair = review(data, data)["curves"]["lcss"]
        self.assertEqual(pair["baseline"]["points"], [[2, 0], [4, 3]])
        self.assertEqual(pair["peak"]["absolute"], 0)

    def test_missing_and_unsupported(self):
        for body in ("", "*DEFINE_CURVE\n80\n0,1\n", "*DEFINE_CURVE\n80\n0,1\n0,2\n",
                     LINE.replace("80", "80,0,0,1")):
            pair = review(MAT+LINE, MAT+body)["curves"]["lcss"]
            self.assertIsNone(pair["peak"])
            self.assertTrue(pair["candidate"]["warning"])

    def test_disjoint_and_removed(self):
        for candidate in ("*NODE\n1,0,0,0\n", MAT+"*DEFINE_CURVE\n80\n3,4\n5,6\n"):
            pair = review(MAT+LINE, candidate)["curves"]["lcss"]
            self.assertIsNone(pair["peak"])

    def test_inline_incomplete(self):
        body = "*MAT_024\n30,1\n0,0\n0,1\n1\n"
        self.assertTrue(review(body, body)["curves"]["lcss"]["baseline"]["warning"])

    def test_rate_table_match_by_value(self):
        base = MAT+"*DEFINE_TABLE\n80\n0.1,50\n10,51\n"+LINE.replace("80","50")+LINE.replace("80","51")
        new = base.replace("0.1,50", "0.05,50").replace("10,51", "10.0,51")
        pairs = review(base, new)["curves"]
        self.assertIsNone(pairs["lcss @ 0.1"]["candidate"])
        self.assertIsNone(pairs["lcss @ 0.05"]["baseline"])
        self.assertEqual(pairs["lcss @ 10"]["peak"]["delta"], 0)

    def test_combined_report_escapes_title(self):
        result = compare(EX/"base.k", EX/"revised.k", materials=True, geometry=True,
                         impact=True, mass_units="kg-mm")
        result["materials"][0]["title"] = "</script><script>alert(1)"
        html = render(result, "a", "b", 0)
        self.assertNotIn("</script><script>alert(1)", html)
        self.assertIn('id="matChart"', html)
