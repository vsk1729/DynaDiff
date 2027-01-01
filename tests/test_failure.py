"""Original MIT synthetic inputs for failure review."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dynadiff import compare
from dynadiff_report import render

EX = Path(__file__).resolve().parents[1] / "examples" / "failure"
MAT = "*MAT_024\n30,1,2,0.3\n"
GIS = "*MAT_ADD_DAMAGE_GISSMO\n30,,1,5\n90,0.2,1,0.5,2\n"
LINE = "*DEFINE_CURVE\n90\n0,1\n1,2\n"


def review(old, new):
    with TemporaryDirectory() as tmp:
        a, b = Path(tmp)/"a.k", Path(tmp)/"b.k"
        for path, data in ((a, old), (b, new)):
            path.write_text("*KEYWORD\n"+MAT+data+"*END\n", encoding="utf8")
        return compare(a, b, failure=True)["failure"]["items"]


class FailureTests(unittest.TestCase):
    def test_linked_change_and_direct_fields(self):
        a, b = EX/"base.k", EX/"revised.k"
        normal = compare(a, b)
        self.assertNotIn("failure", normal)
        result = compare(a, b, failure=True)
        self.assertEqual(result["changes"], normal["changes"])
        self.assertEqual(result["failure"]["counts"], {"linked": 1, "modified": 2})
        g, m, e = result["failure"]["items"]
        self.assertEqual(g["parts"], [[10], [10]])
        self.assertEqual(g["elements"], [1, 1])
        pair = g["curves"]["lcsdg"]
        self.assertEqual(pair["peak"]["x"], 0.25)
        self.assertAlmostEqual(pair["minimum"]["delta"], -0.09)
        self.assertAlmostEqual(pair["maximum"]["delta"], 0.02)
        self.assertFalse(g["curves"]["lcregd"]["changed"])
        self.assertAlmostEqual(m["properties"]["fail"]["delta"], -0.04)
        self.assertEqual(e["properties"]["numfip"]["delta"], 1)

    def test_presence(self):
        self.assertEqual(review("", GIS+LINE)[0]["status"], "added")
        self.assertEqual(review(GIS+LINE, "")[0]["status"], "removed")
        self.assertEqual(review("", ""), [])

    def test_source_line_numbers_ignored(self):
        self.assertEqual(review(GIS+LINE, GIS+"$ note\n"+LINE)[0]["status"], "unchanged")

    def test_direct_edit(self):
        item = review(GIS+LINE, GIS.replace("0.2", "0.3")+LINE)[0]
        self.assertEqual(item["status"], "modified")
        self.assertAlmostEqual(item["properties"]["ecrit"]["delta"], 0.1)

    def test_missing_curve(self):
        item = review(GIS+LINE, GIS)[0]
        self.assertEqual(item["status"], "linked")
        self.assertIn("Candidate", item["warnings"][0])
        self.assertIsNone(item["curves"]["lcsdg"]["peak"])

    def test_unsupported_negative_reference(self):
        item = review(GIS, GIS.replace("90,", "-90,"))[0]
        self.assertIsNone(item["properties"]["lcsdg"]["delta"])
        self.assertTrue(item["curves"]["lcsdg"]["candidate"]["warning"])

    def test_no_extrapolation(self):
        item = review(GIS+LINE, GIS+LINE.replace("0,1\n1,2", "2,1\n3,2"))[0]
        self.assertIn("no comparable", item["warnings"][0])
        self.assertIsNone(item["curves"]["lcsdg"]["peak"])

    def test_table_by_axis_and_reference(self):
        data = GIS+"*DEFINE_TABLE\n90\n0.2,51\n1,52\n"+LINE.replace("90","51")+LINE.replace("90","52")
        item = review(data, data.replace("0.2,51", "0.2,52"))[0]
        self.assertEqual(item["status"], "linked")
        self.assertTrue(item["curves"]["lcsdg @ 0.2"]["changed"])
        self.assertFalse(item["curves"]["lcsdg @ 1"]["changed"])
        self.assertTrue(review(data, data.replace("1,52", "0.2,52"))[0]["warnings"])

    def test_usage(self):
        part = "*PART\nStrip\n55,1,30\n"
        item = review(GIS+LINE+part, GIS+LINE)[0]
        self.assertEqual(item["status"], "usage")
        self.assertEqual(item["parts"], [[55], []])

    def test_warning_for_missing_base(self):
        item = review("", GIS.replace("30,", "40,")+LINE)[0]
        self.assertIn("base material", item["warnings"][0])

    def test_combined_html(self):
        r = compare(EX/"base.k", EX/"revised.k", failure=True, materials=True)
        r["failure"]["items"][0]["warnings"].append("</script><bad>")
        html = render(r, "a", "b", 0)
        for prefix in ("mat", "fail"):
            self.assertEqual(html.count(f'id="{prefix}Chart"'), 1)
        self.assertNotIn("</script><bad>", html)
