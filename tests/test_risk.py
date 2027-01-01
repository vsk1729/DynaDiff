"""Original synthetic MIT comparison inputs for the review policy."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dynadiff import compare
from dynadiff_report import render

EX = Path(__file__).resolve().parents[1] / "examples"
A, B = EX / "risk/base.k", EX / "risk/revised.k"


def review(a, b, **options):
    with TemporaryDirectory() as folder:
        paths = [Path(folder) / n for n in ("a.k", "b.k")]
        for path, text in zip(paths, (a, b)):
            path.write_text("*KEYWORD\n" + text + "*END\n", encoding="utf8")
        return compare(*paths, risk=True, **options)["risk"]


class RiskTests(unittest.TestCase):
    def test_opt_in(self):
        plain = compare(A, B)
        self.assertNotIn("risk", plain)
        report = compare(A, B, risk=True, mass_units="tonne-mm")
        self.assertEqual(plain["changes"], report["changes"])
        self.assertEqual(len(report["changes"]), 7)
        r = report["risk"]
        self.assertEqual((r["score"], r["priority"]), (95, "urgent"))
        self.assertFalse(r["warnings"])
        rows = r["findings"]
        self.assertEqual([f["rule"] for f in rows], [
            "weld_removed", "contact_loss", "failure", "quality", "scaling",
            "gauge", "mass_large", "step_drop", "controls"])
        self.assertIn("302", rows[0]["examples"][0])
        self.assertIn("PID [20]", rows[1]["examples"][0])
        self.assertTrue(all(f["action"] and f["examples"] for f in rows))
        self.assertEqual(json.loads(json.dumps(r, allow_nan=False)), r)
        self.assertIn('id="riskList"', render(report, A, B, 0))
        self.assertNotIn('id="riskList"', render(plain, A, B, 0))

    def test_unchanged_existing_issues(self):
        path = EX / "integrity/revised.k"
        r = compare(path, path, risk=True)["risk"]
        self.assertEqual(r["score"], 0)
        self.assertFalse(r["findings"])

    def test_limits_preserve_totals(self):
        for folder in ("integrity", "quality", "risk"):
            paths = [EX / folder / n for n in ("base.k", "revised.k")]
            def counts(limit):
                r = compare(*paths, risk=True, integrity_limit=limit,
                            timestep_limit=limit, quality_limit=limit)["risk"]
                return {f["rule"]: (f["score"], f["count"]) for f in r["findings"]}
            self.assertEqual(counts(1), counts(0))
            if folder == "integrity":
                self.assertEqual(counts(1)["reference"], (100, 2))
                self.assertEqual(counts(1)["orphan"], (35, 2))

    def test_mass_scope(self):
        r = compare(A, B, risk=True)["risk"]
        self.assertIsNone(r["areas"]["Mass"])
        self.assertIn("--mass-units", " ".join(r["warnings"]))
        p = EX / "quality"
        r = compare(p / "base.k", p / "revised.k", risk=True, mass_units="kg-mm")["risk"]
        self.assertIsNone(r["areas"]["Mass"])
        self.assertIn("incomplete", " ".join(r["warnings"]))

    def test_mass_bands(self):
        deck = "*NODE\n1,0,0,0\n*ELEMENT_MASS\n1,1,100\n"
        for mass, expected in [(100.9, 0), (101, 55), (95, 80)]:
            r = review(deck, deck.replace("100", str(mass)), mass_units="kg-mm")
            self.assertEqual(r["areas"]["Mass"], expected)

    def test_gauge(self):
        deck = "*SECTION_SHELL\n1,2\n1,1,1,1\n"
        for t, score in [(.91, 65), (.9, 80), (1.1, 80)]:
            self.assertEqual(review(deck, deck.replace("1,1,1,1", f"{t},1,1,1"))["score"], score)

    def test_curve_and_title(self):
        a = "*MAT_024_TITLE\nSteel\n30,1,100,0.3\n0,0,80\n*DEFINE_CURVE\n80\n0,0\n1,1\n"
        self.assertEqual(review(a, a.replace("Steel", "Rail"))["score"], 0)
        self.assertEqual(review(a, a.replace("\n1,1", "\n1,2"))["score"], 75)

    def test_repeated_mid(self):
        a = "*MAT_001\n1,1,100,0.3\n" * 2
        r = review(a, a.replace("100", "110"))
        self.assertIn("repeat", " ".join(r["warnings"]))
        self.assertEqual(r["score"], 70)

    def test_text_only_contact(self):
        r = review("*CONTACT_UNKNOWN\n1\n", "*CONTACT_UNKNOWN\n2\n")
        self.assertEqual(r["score"], 0)
        self.assertIn("text-only", " ".join(r["warnings"]))
