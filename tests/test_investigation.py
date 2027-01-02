"""Original synthetic log and keyword fragments only."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from dynadiff import compare, main

ROOT = Path(__file__).resolve().parents[1]/"examples"/"investigation"
BASE = ROOT/"base"


class InvestigationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.new = Path(tmp.name)/"candidate"
        shutil.copytree(ROOT/"revised",self.new)

    def review(self,**kwargs):
        return compare(BASE/"model.k",self.new/"model.k",investigate=(BASE,self.new),
                       **kwargs)["investigation"]

    def test_trace(self):
        r = self.review(hg_limit=5)
        self.assertEqual(r["total"],6)
        solid, stop, energy, dt = r["findings"][:4]
        self.assertEqual(solid["category"],"Negative volume")
        self.assertEqual(solid["initial_jacobian"],[1,-1])
        self.assertEqual(solid["source"],"messag:2")
        self.assertEqual(solid["pid"],10)
        self.assertEqual([l["kind"] for l in solid["links"] if l["change"]],["NODE","MAT_024"])
        self.assertEqual(stop["category"],"Termination")
        self.assertEqual((energy["ratio"],energy["baseline"],energy["time"]),(9,1,10))
        self.assertEqual(energy["links"][1]["change"]["fields"]["t1"],[2,1.4])
        self.assertEqual(dt["value"],2e-7)
        self.assertEqual(dt["baseline"],8e-7)
        self.assertEqual(dt["links"][-1]["id"],30)

    def test_limit_and_threshold(self):
        r = self.review(investigation_limit=1)
        self.assertEqual(r["omitted"],5)
        self.assertEqual(r["findings"][0]["rank"],1)
        self.assertFalse(any(f["status"]=="above limit" for f in self.review(hg_limit=9)["findings"]))
        with self.assertRaises(ValueError):
            self.review(hg_limit=float("nan"))

    def test_conflict_and_unresolved(self):
        (self.new/"d3hsp").write_text("100 smallest timesteps\nsolid 101 20 1e-8\n")
        (self.new/"messag").write_text("negative volume in solid element # 999\n")
        items = self.review()["findings"]
        self.assertFalse(items[0]["links"])
        self.assertIn("not resolved",items[0]["notes"][0])
        dt = next(x for x in items if x["category"]=="Timestep")
        self.assertFalse(dt["links"])
        self.assertIn("conflict",dt["notes"][0])

    def test_incomplete_energy(self):
        (self.new/"matsum").write_text("time = 0\nmat.#= 20 hgeng= 1\ntime = 1\nmat.#= 20 inten= 0\n")
        r = self.review()
        self.assertFalse(any(f["category"]=="Hourglass" for f in r["findings"]))
        self.assertIn("incomplete candidate hourglass"," ".join(r["warnings"]))

    def test_zero_energy_and_no_extrapolation(self):
        (self.new/"matsum").write_text("time = 0\nmat.#= 20 hgeng= 1 inten= 0\ntime = 50\nmat.#= 20 hgeng= 5 inten= 0\n")
        f = next(f for f in self.review(hg_limit=0)["findings"] if f["category"]=="Hourglass")
        self.assertIsNone(f["baseline"])
        self.assertIsNone(f["ratio"])
        self.assertEqual(f["status"],"contributor")

    def test_generic_error_and_controller(self):
        (self.new/"messag").write_text("*** Error 111\n  material 30 invalid\n\ntime step controlled by shell element 201\n")
        items = self.review()["findings"]
        self.assertEqual(items[0]["links"][0]["kind"],"MAT_024")
        self.assertTrue(any(f.get("pid")==20 and "controlled by" in f["observed"] for f in items))

    def test_cli(self):
        out = self.new/"review.html"
        args = [str(BASE/"model.k"),str(self.new/"model.k"),"--investigate",str(BASE),str(self.new),
                "--hg-limit","5","--json","--html",str(out),"--no-3d"]
        with redirect_stdout(StringIO()) as stdout:
            self.assertEqual(main(args),1)
        self.assertEqual(json.loads(stdout.getvalue())["investigation"]["total"],6)
        self.assertIn("Solver investigation",out.read_text(encoding="utf-8"))
        with self.assertRaises(SystemExit),redirect_stderr(StringIO()):
            main(["--investigate",str(BASE),str(self.new)])
