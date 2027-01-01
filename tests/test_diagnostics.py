"""Invented text-only log fragments for parser and report tests."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dynadiff import main
from dynadiff_diagnostics import compare_diagnostics
from dynadiff_diagnostic_view import standalone

EX = Path(__file__).resolve().parents[1]/"examples"/"diagnostics"
A,B = EX/"base",EX/"revised"
WARNING = "*** Warning 92001 (SYN+4)\n  node 7 of contact interface 51 moved -0.5D-02\n"
END = "N o r m a l   t e r m i n a t i o n\n"


def review(a,b,**options):
    with TemporaryDirectory() as tmp:
        paths = [Path(tmp)/side for side in ("old","new")]
        for directory,files in zip(paths,(a,b)):
            directory.mkdir()
            if isinstance(files,str):
                files = {"messag":files}
            for name,text in files.items():
                (directory/name).write_text(text,encoding="utf-8")
        return compare_diagnostics(*paths,**options)


class DiagnosticsTests(unittest.TestCase):
    def test_demo(self):
        r = compare_diagnostics(A,B)
        self.assertEqual(r["counts"],{"persistent":2,"new":3,"not seen":1,"increased":2,"decreased":2})
        self.assertEqual(r["candidate"]["termination"],"error")
        self.assertEqual(r["records"][0]["candidate"]["source"],"messag:8")
        limit = next(x for x in r["records"] if x["code"]=="shell 441 · PID 10")
        self.assertAlmostEqual(limit["delta"],-3e-7,places=12)
        json.dumps(r,allow_nan=False)

    def test_identical_and_reordered(self):
        self.assertFalse(compare_diagnostics(A,A)["changed"])
        a = "*** Warning 81 (SYN+3)\n  node 6\n"
        b = "*** Error 2\n  element 5\n"
        self.assertFalse(review(a+b+END,b+a+END)["changed"])

    def test_repeated_code_distinct_entities(self):
        r = review(WARNING+END,WARNING*2+WARNING.replace("node 7","node 8")+END)
        self.assertEqual(r["counts"],{"changed":1,"new":1})
        self.assertEqual(r["records"][1]["candidate"]["count"],2)

    def test_notice_and_fortran_value(self):
        r = review(WARNING,WARNING.replace("-0.5D-02","-0.1E+00"))
        item = r["records"][0]
        self.assertEqual(item["category"],"initial penetration")
        self.assertAlmostEqual(item["delta"],.095)

    def test_leading_count(self):
        a = "*** Warning 15 number of initial penetrations detected\n"
        r = review(a,a.replace("15","9"))
        self.assertEqual(r["records"][0]["delta"],-6)

    def test_cycle_minimum(self):
        a = "1 t 0.0 dt 5.00E-7\n2 t 0.1 dt 2.00D-7\n3 t 0.2 dt 4.00E-7\n"
        b = "1 t 0.0 dt 1.00E-7\n"
        item = review(a,b)["records"][0]
        self.assertEqual(item["baseline"]["source"],"messag:2")
        self.assertEqual(item["baseline"]["value"],2e-7)
        self.assertEqual(item["status"],"decreased")

    def test_unfinished_does_not_resolve(self):
        for stop in ("Error termination\n","1 t 0.0 dt 1E-6\n"):
            r = review(WARNING+END,stop)
            self.assertIn("not seen",r["counts"])
            self.assertNotIn("resolved",r["counts"])
        self.assertEqual(review(WARNING+END,END)["counts"],{"resolved":1})

    def test_families_separate(self):
        r = review({"d3hsp":WARNING,"messag":WARNING+END},{"messag":WARNING+END})
        self.assertEqual(r["counts"],{"unassessed":1,"persistent":1})
        self.assertTrue(r["warnings"])

    def test_rank_coverage(self):
        r = review({"mes0000":WARNING,"mes0001":WARNING},{"mes0000":WARNING})
        self.assertEqual(r["counts"],{"unassessed":1})
        self.assertEqual(r["records"][0]["baseline"]["count"],2)

    def test_error_count_and_limit(self):
        bad = "*** Fatal error 711 (SYN+3)\n   example\n"
        r = review(bad+END,bad*2+END)
        self.assertEqual(r["counts"],{"increased":1})
        limit = compare_diagnostics(A,B,1)
        self.assertEqual(limit["omitted"],9)
        self.assertEqual(limit["counts"],compare_diagnostics(A,B,0)["counts"])

    def test_invalid_inputs(self):
        for bad in ("", "abc\0x", "minimum time step = 1e400"):
            with self.assertRaises(ValueError):
                review(END,bad)
        with self.assertRaises(ValueError):
            review({},END)
        with self.assertRaises(ValueError):
            compare_diagnostics(A,B,-1)

    def test_safe_html(self):
        r = review(END,"*** Error 9 </script><bad>\n")
        self.assertNotIn("</script><bad>",standalone(r))

    def test_standalone_cli(self):
        out = StringIO()
        with redirect_stdout(out):
            status = main(["--diagnostics",str(A),str(B),"--json"])
        self.assertEqual(status,1)
        self.assertEqual(json.loads(out.getvalue())["diagnostics"]["candidate"]["termination"],"error")

    def test_combined_cli(self):
        deck = str(EX.parent/"crash"/"base.k")
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()),redirect_stderr(StringIO()):
            path = Path(tmp)/"compare.html"
            args = [deck,deck,"--diagnostics",str(A),str(B),"--html",str(path)]
            self.assertEqual(main(args),1)
            self.assertIn('id="diagPanel"',path.read_text(encoding="utf8"))
            with self.assertRaises(SystemExit):
                main(args)

    def test_shorter_run(self):
        r = review(WARNING+"50 t 0.5 dt 1.0e-4\n"+END,"25 t 0.25 dt 1.0e-4\n"+END)
        self.assertEqual(r["counts"]["not seen"],1)
        self.assertTrue(r["warnings"])
