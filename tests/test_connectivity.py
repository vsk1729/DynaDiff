"""Original synthetic MIT weld fragments. No external solver decks."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dynadiff import compare
from dynadiff_report import render

EX = Path(__file__).resolve().parents[1] / "examples"
NODES = "*NODE\n1,0,0,0\n2,0,0,1\n"
LINK = "*CONSTRAINED_SPOTWELD_ID\n5\n1,2,100,200\n"
BEAM = "*ELEMENT_BEAM\n9,40,1,2,3\n*PART\nWeld\n40,6,7\n*SECTION_BEAM\n6,9\n*MAT_100\n7,1,10\n"


def check(a, b, tol=0):
    with TemporaryDirectory() as folder:
        paths = [Path(folder)/name for name in ("a.k", "b.k")]
        for path, data in zip(paths, (a, b)):
            path.write_text("*KEYWORD\n"+data+"*END\n", encoding="utf8")
        return compare(*paths, tol, welds=True)["welds"]


class Connectivity(unittest.TestCase):
    def test_host_reassignment_and_duplicates(self):
        paths = [EX/"connectivity"/name for name in ("base.k", "revised.k")]
        result = compare(*paths, welds=True, geometry=True, preview_limit=1, materials=True, impact=True)
        json.dumps(result, allow_nan=False)
        review = result["welds"]
        self.assertEqual(review["counts"], {"modified": 3, "added": 1, "removed": 1})
        self.assertEqual(review["flagged"], [0, 3])
        self.assertEqual([p["delta"] for p in review["pairs"]], [-4, 3])
        by_id = {r["id"]: r for r in review["records"]}
        self.assertEqual(by_id[201]["reasons"], ["host PIDs"])
        self.assertEqual(by_id[201]["fields"], {})
        self.assertEqual(by_id[202]["new_flags"], ["duplicate connectivity"])
        self.assertEqual(by_id[202]["candidate"]["peers"], ["SPOTWELD 303"])
        self.assertEqual(by_id[301]["new_flags"], ["no direct host"])
        self.assertEqual(by_id[301]["fields"]["sn"], [4000, 4200])
        self.assertEqual(by_id[303]["candidate"]["multiplicity"], 2)
        self.assertIn('id="weldPanel"', render(result, *paths, 0))
        regular = compare(*paths)
        self.assertNotIn("welds", regular)
        self.assertEqual(regular["changes"], result["changes"])

    def test_motion_and_tolerance(self):
        a = NODES+LINK
        b = a.replace("0,0,1", "0,0,1.5")
        row = check(a, b)["records"][0]
        self.assertEqual(row["motion"], [{"node": 2, "distance": .5}])
        self.assertEqual(row["candidate"]["length"], 1.5)
        self.assertEqual(check(a, b, .5)["counts"], {"unchanged": 1})

    def test_missing_node_is_not_zero_length(self):
        r = check(NODES+LINK, NODES+LINK.replace("1,2,", "1,8,"))["records"][0]
        self.assertIn("missing node", r["new_flags"])
        self.assertIsNone(r["candidate"]["length"])
        self.assertEqual(r["candidate"]["missing"], [8])

    def test_degenerate(self):
        r = check(NODES+LINK, NODES+LINK.replace("1,2,", "1,1,"))["records"][0]
        self.assertIn("repeated node", r["new_flags"])
        self.assertIn("coincident endpoints", r["new_flags"])

    def test_reversal_of_anonymous_pair(self):
        a = NODES+"*CONSTRAINED_SPOTWELD\n1,2,20,30\n"
        r = check(a, a.replace("1,2,20", "2,1,20"))["records"][0]
        self.assertEqual(r["id"], "1-2")
        self.assertEqual(r["reasons"], ["order"])

    def test_material_and_section_change(self):
        a = NODES+BEAM
        b = a.replace("7,1,10", "7,1,20").replace("6,9", "6,2")
        r = check(a, b)["records"][0]
        self.assertIn("material", r["reasons"])
        self.assertIn("section", r["reasons"])
        self.assertIn("review section", r["new_flags"])
        self.assertEqual(r["candidate"]["nodes"], [1, 2])

    def test_lost_classification(self):
        a = NODES+BEAM
        b = a.replace("MAT_100", "MAT_001")
        self.assertEqual(check(a,b)["records"][0]["reasons"], ["lost weld classification"])
        self.assertEqual(check(b,a)["records"][0]["reasons"], ["gained weld classification"])
        self.assertEqual(check(b,b)["records"], [])

    def test_solid_does_not_host_itself(self):
        w = compare(EX/"weld-a.k", EX/"weld-b.k", welds=True)["welds"]
        r = next(row for row in w["records"] if row["id"] == 220)
        self.assertEqual(r["candidate"]["hosts"], [[]]*8)
        self.assertEqual(r["reasons"], ["rewired"])
        self.assertIsNone(r["baseline"]["length"])

    def test_ambiguous_end_is_excluded(self):
        a = NODES+LINK+"*ELEMENT_SHELL\n1,11,1,2,3,4\n"
        b = a+"*ELEMENT_SOLID\n2,22,1,3,4,5,6,7,8,9\n"
        w = check(a, b)
        self.assertEqual(w["pairs"], [dict(pids=[11,11], baseline=1, candidate=0, delta=-1)])
        self.assertEqual(w["records"][0]["new_flags"], ["multiple host PIDs"])
