import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

from dynadiff import compare, main, read_deck


class EngineeringChanges(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.a = Path(folder.name) / "a.k"
        self.b = self.a.with_name("b.k")

    def changes(self, old, new):
        self.a.write_text(old, encoding="utf8")
        self.b.write_text(new, encoding="utf8")
        result = compare(self.a, self.b)
        self.assertFalse(any(result["skipped"].values()))
        return result["changes"]

    def test_material_aliases(self):
        lines = "Steel\n30,7.85D-9,210000,.3,350,0,.25\n0,0,81,0,1"
        before = "*MAT_024_TITLE\n" + lines
        after = "*MAT_PIECEWISE_LINEAR_PLASTICITY_TITLE\n" + lines
        self.assertFalse(self.changes(before, after))
        change, = self.changes(before, after.replace("350", "400").replace("81", "82"))
        self.assertEqual(change["fields"], {"lcss": [81, 82], "sigy": [350, 400]})

    def test_blank_rate_line(self):
        a = "*MAT_024\n9,1,2,.3\n\n0,.1\n250,310"
        c, = self.changes(a, a.replace("310", "320"))
        self.assertEqual(c["fields"], {"ess2": [310, 320]})

    def test_fixed_width_blank_fields(self):
        m = "*MAT_024\n" + f"{9:10}{1:10}{2:10}{.3:10}\n{80:30}"
        self.assertFalse(self.changes(m, "*MAT_24\n9,1,2,.3\n,,80"))

    def test_curve_points(self):
        a = "*DEFINE_CURVE\n1\n" + f"{0:20}{300:20}\n{.1:20}{400:20}"
        b = "*DEFINE_CURVE\n1\n0,300\n.1,420\n.2,500"
        c, = self.changes(a, b)
        self.assertEqual(c["fields"], {"point[2]": [[.1, 400], [.1, 420]],
                                       "point[3]": [None, [.2, 500]]})

    def test_shells_share_identity(self):
        a = "*ELEMENT_SHELL\n1,2,3,4,5,6"
        b = a.replace("SHELL", "SHELL_THICKNESS") + "\n1.2,1.3,1.3,1.2"
        c, = self.changes(a, b)
        self.assertEqual(c["status"], "modified")
        self.assertEqual(c["fields"]["t2"], [None, 1.3])

    def test_multiple_thickness_records(self):
        t = "".join(f"{1.2:16}" for _ in range(4))
        a = f"*ELEMENT_SHELL_THICKNESS\n1,9,3,4,5,6\n{t}\n2,9,4,5,6,7\n1,1,1,1"
        b = a.replace("1,1,1,1", "1,1,1,2")
        c, = self.changes(a, b)
        self.assertEqual((c["id"], c["baseline"], c["fields"]), (2, "a.k:4", {"t4": [1, 2]}))

    def test_weld_id(self):
        a = "*CONSTRAINED_SPOTWELD_ID\n8\n1,2,100,200,2,2\n9\n2,4,150,200"
        c, = self.changes(a, a.replace("2,4,150", "2,5,160"))
        self.assertEqual(c["id"], 9)
        self.assertEqual(c["fields"], {"n2": [4, 5], "sn": [150, 160]})

    def test_pair_weld(self):
        a = "*CONSTRAINED_SPOTWELD\n1,9,20,30\n2,8,10,30"
        b = "*CONSTRAINED_SPOTWELD\n2,8,10,30\n1,9,20,35"
        c, = self.changes(a, b)
        self.assertEqual((c["id"], c["fields"]), ("1-9", {"ss": [30, 35]}))

    def test_reject_incomplete_and_duplicates(self):
        for bad in ("*ELEMENT_SHELL_THICKNESS\n1,2,3,4,5,6\n*END",
                    "*CONSTRAINED_SPOTWELD_ID\n5", "*DEFINE_CURVE\n42\n1,",
                    "*MAT_024\n5,1\n*MAT_24\n5,2",
                    "*CONSTRAINED_SPOTWELD\n1,2\n2,1"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.a.write_text(bad)
                read_deck(self.a)

    def test_report_and_strict(self):
        self.a.write_text("*PART\n</script><img>\n1,2,3\n*CONTACT_UNKNOWN")
        self.b.write_text("*PART\nNew\n1,2,3")
        report = self.a.with_suffix(".html")
        args = [str(self.a), str(self.b), "--html", str(report), "--json", "--strict"]
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            self.assertEqual(main(args), 2)
            self.assertIn(1, [c["id"] for c in json.loads(out.getvalue())["changes"]])
            html = report.read_text(encoding="utf8")
            self.assertNotIn("</script><img>", html)
            self.assertIn("*CONTACT_UNKNOWN", html)
            with self.assertRaises(SystemExit):
                main(args)
            self.assertEqual(html, report.read_text(encoding="utf8"))

    def test_demo_counts(self):
        root = Path(__file__).resolve().parents[1] / "examples"
        r = compare(root / "rail-a.k", root / "rail-b.k")
        self.assertEqual(len(r["changes"]), 6)
        self.assertFalse(any(r["skipped"].values()))
