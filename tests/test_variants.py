"""Multi-run comparisons with original synthetic data."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import csv
import json
import shutil
import unittest

from dynadiff import main
from dynadiff_variants import assess, compare_variants, export_csv
from examples.variant_demo import generate


class VariantTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/"runs"
        generate(self.root)
        self.base = self.root/"baseline"
        self.paths = [self.root/n for n in ("stiffer","softer","repeat","partial","balanced")]
        self.goals = ["NODOUT 101/X/peak=lower","SECFORC 71/X/peak=lower"]

    def test_goals_and_partial(self):
        r = compare_variants(self.base,self.paths,goals=self.goals,tolerance=2,
                             time_unit="ms",accel_unit="m/s2")
        self.assertEqual([v["name"] for v in r["runs"]],["balanced","repeat","softer","stiffer","partial"])
        best, repeat, mixed, last, short = r["runs"]
        self.assertEqual(best["improved"],2)
        self.assertEqual(repeat["neutral"],2)
        self.assertEqual((mixed["regressed"],mixed["improved"]),(1,1))
        self.assertEqual(last["regressed"],2)
        self.assertIsNone(short["rank"])
        self.assertFalse(short["cells"])
        self.assertAlmostEqual(best["cells"]["NODOUT 101/X/delta_v"]["value"],-.5)
        self.assertAlmostEqual(best["cells"]["SECFORC 71/X/impulse"]["value"],1880)
        self.assertEqual(mixed["scores"]["SECFORC 71/X"]["lag"],3)
        self.assertIsNone(r["definitions"]["NODOUT 101/Y/time"]["baseline"])

    def test_no_goals_and_ties(self):
        other = self.root/"copy"
        shutil.copytree(self.paths[2],other)
        r = compare_variants(self.base,[*self.paths,other])
        self.assertEqual([v["rank"] for v in r["runs"][:3]],[1,1,3])
        self.assertEqual(r["runs"][0]["name"],"repeat")
        self.assertTrue(all(v["improved"]==v["regressed"]==0 for v in r["runs"]))

    def test_missing_and_extra(self):
        (self.paths[0]/"nodout").unlink()
        (self.paths[1]/"rcforc").write_text("slave 9 time 0 x 1 y 0 z 0\n")
        a,b = compare_variants(self.base,self.paths[:2],time_unit="ms",accel_unit="m/s2")["runs"]
        self.assertEqual(a["added"],["RCFORC 9 side A"])
        self.assertEqual(b["notes"]["NODOUT 101"],"missing")
        self.assertIsNone(b["rank"])

    def test_signed_tolerance(self):
        self.assertEqual(assess(-10,-9,"higher",0)["status"],"improved")
        self.assertEqual(assess(-10,-9,"lower",0)["percent"],10)
        self.assertEqual(assess(10,10.1,"higher",1)["status"],"within tolerance")
        self.assertIsNone(assess(0,1,"higher",2)["percent"])

    def test_fixed_window(self):
        with (self.paths[0]/"secforc").open("a") as out:
            print("71 61 999 0 0 999",file=out)
        r = compare_variants(self.base,self.paths[:2])
        v = next(v for v in r["runs"] if v["name"]=="stiffer")
        self.assertEqual(v["cells"]["SECFORC 71/X/peak"]["value"],108)

    def test_invalid(self):
        for paths,goal in [([],[]),([self.base,self.paths[0]],[]),(self.paths,["X=lower"]),
                           (self.paths,self.goals*2),(self.paths,["NODOUT 101/Y/time=higher"])]:
            with self.assertRaises(ValueError):
                compare_variants(self.base,paths,goals=goal)

    def test_cli_csv_and_no_overwrite(self):
        html, out = self.root/"out.html",self.root/"out.csv"
        args = ["--variants",str(self.base),*map(str,self.paths),"--goal",self.goals[0],
                "--html",str(html),"--csv",str(out),"--json"]
        with redirect_stdout(StringIO()) as stdout:
            self.assertEqual(main(args),1)
        r = json.loads(stdout.getvalue())["variants"]
        with out.open(encoding="utf-8-sig",newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows),len(r["definitions"])*len(self.paths))
        self.assertEqual(rows[0]["variant"],r["runs"][0]["name"])
        self.assertEqual(rows[-1]["status"],"unavailable")
        self.assertIn("KPI heatmap",html.read_text(encoding="utf-8"))
        with self.assertRaises(SystemExit),redirect_stderr(StringIO()):
            main(args)
        r["runs"][0]["name"]="=1+1"
        buf = StringIO()
        export_csv(r,buf)
        self.assertIn("'=1+1",buf.getvalue())
