"""Acceptance checks use original invented ASCII fixtures."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from dynadiff import main
from dynadiff_gates import evaluate_runs, load_config, validate

ROOT = Path(__file__).resolve().parents[1]/"examples"/"gates"
CONFIG = ROOT/"limits.json"


class GateTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run_dir = Path(tmp.name)/"run"
        shutil.copytree(ROOT/"reference",self.run_dir)
        self.log = self.run_dir/"messag"
        self.g = self.run_dir/"glstat"

    def check_run(self, config=None):
        report = evaluate_runs([self.run_dir],config or load_config(CONFIG))
        return {c["key"]:c for c in report["runs"][0]["checks"]}

    def test_demo(self):
        report = evaluate_runs([ROOT/p for p in ("reference","revision","aborted")],load_config(CONFIG))
        self.assertEqual([r["status"] for r in report["runs"]],["PASS","WARN","FAIL"])
        self.assertTrue(report["blocked"])
        checks = {c["key"]:c for c in report["runs"][2]["checks"]}
        self.assertEqual(checks["energy_ratio_error_pct"]["time"],20)
        self.assertEqual(checks["minimum_end_time"]["value"],40)
        self.assertEqual(checks["energy_residual_pct"]["value"],8)
        self.assertEqual(checks["termination"]["status"],"FAIL")

    def test_termination_is_mandatory(self):
        for text in ("", "in progress", "abnormal termination\nnormal termination",
                     "*** Fatal error 99200\nnormal termination","*** Error 99004\nnormal termination"):
            self.log.write_text(text)
            self.assertEqual(self.check_run()["termination"]["status"],"FAIL")
        self.log.unlink()
        self.assertEqual(self.check_run()["termination"]["status"],"FAIL")

    def test_rank_error_overrides_normal(self):
        (self.run_dir/"mes0001").write_text("Error termination")
        c = self.check_run()["termination"]
        self.assertEqual(c["status"],"FAIL")
        self.assertIn("mes0001:1",c["note"])

    def test_missing_and_malformed(self):
        text = self.g.read_text()
        self.g.write_text(text.replace("hourglass energy","unsupported",1))
        self.assertEqual(self.check_run()["hourglass_pct"]["status"],"FAIL")
        for content in ("", text.replace("1.01000000E+00","NaN",1), "time = 0\nadded mass = 0"):
            self.g.write_text(content)
            self.assertEqual(self.check_run()["added_mass_pct"]["status"],"FAIL")
        self.g.unlink()
        self.assertEqual(self.check_run()["energy_ratio_error_pct"]["status"],"FAIL")

    def test_zero_denominators(self):
        self.g.write_text("".join(f"time = {t}\ntotal energy = 0\nexternal work = 0\ninternal energy = 0\nhourglass energy = 0\n" for t in range(2)))
        checks = self.check_run()
        for key in ("hourglass_pct","energy_residual_pct"):
            self.assertIn("zero denominator",checks[key]["note"])
            self.assertEqual(checks[key]["status"],"FAIL")

    def test_external_work_and_peak_denominator(self):
        self.g.write_text("time = 0\ntotal energy = 100\nexternal work = 2\ninternal energy = 1\nhourglass energy = -5\n"
                          "time = 1\ntotal energy = 120\nexternal work = 22\ninternal energy = 100\nhourglass energy = 3\n")
        checks = self.check_run()
        self.assertEqual(checks["energy_residual_pct"]["value"],0)
        self.assertEqual(checks["hourglass_pct"]["value"],5)
        self.assertEqual(checks["hourglass_pct"]["time"],0)

    def test_threshold_boundaries(self):
        text = self.g.read_text()
        for value, expected in (("0.98","PASS"),("1.05","WARN"),("1.051","FAIL")):
            self.g.write_text(text.replace("1.01000000E+00",value))
            self.assertEqual(self.check_run()["energy_ratio_error_pct"]["status"],expected)
        self.assertEqual(self.check_run({"added_mass":{"warn":.15,"fail":.2}})["added_mass"]["status"],"PASS")

    def test_strict_config(self):
        for config in ({}, {"bad":0},{"minimum_end_time":True},{"warnings":{"warn":1,"fail":0}},
                       {"warnings":{"fail":1}},{"warnings":{"warn":0,"fail":float("inf")}}):
            with self.assertRaises(ValueError):
                validate(config)
        bad = self.run_dir/"bad.json"
        bad.write_text('{"minimum_end_time":1,"minimum_end_time":0}')
        with self.assertRaises(ValueError):
            load_config(bad)

    def test_ci(self):
        for name,flags,status,code in (("reference",[],"PASS",0),("revision",[],"WARN",0),
                                       ("revision",["--fail-on-warn"],"WARN",1),("aborted",[],"FAIL",1)):
            with redirect_stdout(StringIO()) as out:
                result = main(["--gates",str(ROOT/name),"--gate-config",str(CONFIG),"--json",*flags])
            self.assertEqual(result,code)
            self.assertEqual(json.loads(out.getvalue())["gates"]["status"],status)
        for args in (["--gates",str(ROOT)],["--fail-on-warn"],["--gates",str(ROOT),"--gate-config",str(CONFIG),"--strict"]):
            with self.assertRaises(SystemExit),redirect_stderr(StringIO()):
                main(args)

    def test_report_and_no_overwrite(self):
        html = self.run_dir/"quality.html"
        self.log.write_text("*** Error 99000\n  </script><svg>\nError termination")
        args = ["--gates",str(self.run_dir),"--gate-config",str(CONFIG),"--html",str(html)]
        with redirect_stdout(StringIO()):
            self.assertEqual(main(args),1)
        self.assertIn("Crash simulation acceptance",html.read_text(encoding="utf8"))
        self.assertNotIn("</script><svg>",html.read_text(encoding="utf8"))
        with self.assertRaises(SystemExit),redirect_stderr(StringIO()):
            main(args)
