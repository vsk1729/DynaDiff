"""Invented ASCII histories and explicit checks of matched-time arithmetic."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dynadiff import main
from dynadiff_results import compare_results
from dynadiff_report import render_runs

EX = Path(__file__).resolve().parents[1]/"examples"
A,B = EX/"results"/"base",EX/"results"/"revised"


def review(a,b,**kw):
    with TemporaryDirectory() as root:
        paths = [Path(root)/p for p in ("a","b")]
        for folder,files in zip(paths,(a,b)):
            folder.mkdir()
            for name,text in files.items():
                (folder/name).write_text(text,encoding="utf8")
        return compare_results(*paths,**kw)


def global_energy(*points):
    return {"glstat":"".join(f"time...... {t}\ninternal energy... {v}\n" for t,v in points)}


def part_energy(*points):
    return {"matsum":"".join(f"time = {t}\n mat.#= 40 inten= {v} hgeng= 0\n" for t,v in points)}


class ResultsTests(unittest.TestCase):
    def test_example(self):
        r = compare_results(A,B)
        self.assertTrue(r["changed"])
        self.assertEqual(r["curves"]["energy balance residual"]["end"],[2,11])
        self.assertEqual(r["curves"]["hourglass energy"]["delta"],12)
        self.assertAlmostEqual(r["curves"]["added mass"]["delta"],.17)
        self.assertEqual(r["curves"]["internal energy"]["peak"]["x"],56)
        self.assertEqual([p["delta"] for p in r["parts"]],[100,-55,-15])
        self.assertEqual(r["parts"][0]["names"][1],"Rail extension")
        self.assertEqual(sum(p["delta"] for p in r["parts"]),r["curves"]["internal energy"]["delta"])
        self.assertEqual(r["parts"][0]["curves"]["added mass"]["end"],[.075,.16])
        json.dumps(r,allow_nan=False)

    def test_identical(self):
        self.assertFalse(compare_results(A,A)["changed"])

    def test_one_file(self):
        r = compare_results(A/"glstat",B/"glstat")
        self.assertEqual(r["parts"],[])
        self.assertIn("energy ratio",r["curves"])
        self.assertFalse(compare_results(A/"matsum",B/"matsum")["curves"])

    def test_unequal_grids(self):
        a = global_energy((0,0),(2,20),(4,40))
        b = global_energy((1,12),(3,25))
        r = review(a,b)
        c = r["curves"]["internal energy"]
        self.assertTrue(r["warnings"])
        self.assertEqual(c["end"],[30,25])
        self.assertEqual(c["difference"],[[1,2],[2,-1.5],[3,-5]])

    def test_part_common_window(self):
        r = review(part_energy((0,3),(4,11)),part_energy((1,10),(3,20)))
        self.assertEqual(r["window"],[1,3])
        self.assertEqual(r["parts"][0]["delta"],6)

    def test_absent_parts(self):
        a = part_energy((0,0),(1,1))
        b = {"matsum":a["matsum"].replace("40","41")}
        r = review(a,b)
        self.assertEqual([p["status"] for p in r["parts"]],["baseline only","candidate only"])
        self.assertTrue(all(p["delta"] is None for p in r["parts"]))

    def test_disjoint_and_single_time(self):
        a = global_energy((0,1),(1,2))
        b = global_energy((2,7))
        self.assertIsNone(review(a,b)["curves"]["internal energy"]["end"])
        self.assertEqual(review(a,global_energy((1,3)))["curves"]["internal energy"]["delta"],1)

    def test_partial(self):
        a = global_energy((0,1),(1,2),(2,4))
        b = {"glstat":a["glstat"].replace("internal energy... 2\n","")}
        r = review(a,b)
        self.assertTrue(r["candidate"]["warnings"])
        self.assertIsNone(r["curves"]["internal energy"]["peak"])

    def test_limit(self):
        r = compare_results(A,B,1)
        self.assertEqual(r["omitted"],2)
        self.assertEqual(len(r["parts"]),3)
        self.assertNotIn("curves",r["parts"][1])
        self.assertEqual(compare_results(A,B,0)["omitted"],0)

    def test_fortran(self):
        a = global_energy((0,"1.0D+02"),(1,"2.5-02"))
        self.assertEqual(review(a,a)["curves"]["internal energy"]["baseline"]["points"],[[0,100],[1,.025]])

    def test_invalid_inputs(self):
        good = global_energy((0,4))
        for bad in ({},{"glstat":"\0binary"},{"glstat":"unsupported"},global_energy((0,5),(0,3)),
                    global_energy((1,5),(0,3)),global_energy((1,"****")),global_energy((2,"NaN"))):
            with self.assertRaises(ValueError):
                review(good,bad)
        with self.assertRaises(ValueError):
            compare_results(A,B,-1)

    def test_safe_names(self):
        r = compare_results(A,B)
        r["parts"][0]["names"][0] = "</script><bad>"
        self.assertNotIn("</script><bad>",render_runs({"results":r}))

    def test_combined_cli(self):
        deck = str(EX/"crash"/"base.k")
        with TemporaryDirectory() as tmp,redirect_stdout(StringIO()) as out:
            path = Path(tmp)/"out.html"
            args = ["--results",str(A),str(B),"--diagnostics",str(EX/"diagnostics"/"base"),
                    str(EX/"diagnostics"/"revised"),"--json","--html",str(path)]
            self.assertEqual(main([deck,deck]+args),1)
            report = json.loads(out.getvalue())
            self.assertEqual(report["changes"],[])
            self.assertTrue(report["results"]["changed"])
            html = path.read_text(encoding="utf8")
            self.assertIn('id="resPanel"',html)
            self.assertIn('id="diagPanel"',html)

    def test_all_part_metrics_retained(self):
        part = compare_results(A,B,1)["parts"][1]
        self.assertNotIn("curves",part)
        self.assertAlmostEqual(part["metrics"]["added mass"]["delta"],.051)
        self.assertAlmostEqual(part["metrics"]["hourglass energy"]["delta"],3.6)
        self.assertAlmostEqual(part["metrics"]["kinetic energy"]["delta"],-9.9)

    def test_missing_family(self):
        r = compare_results(A,B/"glstat")
        self.assertIn("matsum missing from one run",r["warnings"])
        self.assertTrue(all(p["delta"] is None for p in r["parts"]))
