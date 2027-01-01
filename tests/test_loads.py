"""Original MIT synthetic inputs for boundary condition and load case review."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dynadiff import compare
from dynadiff_report import render

EX = Path(__file__).resolve().parents[1] / "examples/loads"
A, B = EX / "base.k", EX / "revised.k"
LINE = "*DEFINE_CURVE\n10\n0,0\n2,2\n"


def review(a, b):
    with TemporaryDirectory() as folder:
        paths = [Path(folder) / n for n in ("a.k", "b.k")]
        for path, text in zip(paths, (a, b)):
            path.write_text("*KEYWORD\n" + text + "*END\n", encoding="utf8")
        return compare(*paths, loads=True)["loads"]


class LoadCases(unittest.TestCase):
    def test_report(self):
        plain = compare(A, B)
        self.assertNotIn("loads", plain)
        result = compare(A, B, loads=True, risk=True)
        self.assertEqual(plain["changes"], result["changes"])
        self.assertIn('id="loadPanel"', render(result, A, B, 0))
        self.assertNotIn('id="loadPanel"', render(plain, A, B, 0))
        r = json.loads(json.dumps(result["loads"], allow_nan=False))
        self.assertEqual(r["counts"], dict(removed=1, indirect=3, modified=2))
        by = {row["kind"]:row for row in r["records"]}
        self.assertEqual(by["INITIAL_VELOCITY_NODE"]["fields"]["vx"], [-15, -17])
        self.assertEqual(by["RIGIDWALL_PLANAR"]["fields"]["fric"], [.1, .15])
        self.assertEqual(by["BOUNDARY_SPC_NODE"]["context"]["dofz"], 1)
        self.assertEqual(by["BOUNDARY_SPC_SET"]["sets"]["nsid"]["lost_examples"], [2])
        load = by["LOAD_NODE_SET"]
        self.assertEqual(load["status"], "indirect")
        self.assertEqual(load["context"]["dof"], 2)
        self.assertEqual(load["sets"]["nsid"]["gained_examples"], [3])
        self.assertEqual(load["curves"]["lcid"]["peak"]["delta"], 8)
        self.assertEqual(by["BOUNDARY_PRESCRIBED_MOTION_NODE"]["curves"]["lcid"]["peak"]["delta"], -4)

    def test_same(self):
        r = compare(A, A, loads=True)["loads"]
        self.assertEqual(r["counts"], {"unchanged":6})
        self.assertEqual(r["records"], [])

    def test_scale_only(self):
        a = LINE + "*LOAD_NODE_POINT\n1,3,10,-2\n"
        row, = review(a, a.replace("-2", "3"))["records"]
        self.assertEqual(row["fields"], {"sf":[-2, 3]})
        self.assertFalse(row["curves"]["lcid"]["changed"])
        self.assertEqual(row["curves"]["lcid"]["peak"]["delta"], 10)

    def test_shared_interval(self):
        card = "*LOAD_BODY_Z\n10,2\n"
        row, = review(card + LINE, card + LINE.replace("0,0", "1,4"))["records"]
        self.assertEqual(row["curves"]["lcid"]["overlap"], [1, 2])
        self.assertEqual(row["curves"]["lcid"]["peak"], dict(x=1, delta=6, absolute=6))

    def test_no_extrapolation(self):
        card = "*LOAD_RIGID_BODY\n5,1,10\n"
        for rhs in ("", LINE.replace("0,0\n2,2", "4,0\n6,2"), LINE.replace("2,2", "0,2")):
            row, = review(card + LINE, card + rhs)["records"]
            self.assertIsNone(row["curves"]["lcid"]["peak"])
            self.assertTrue(row["warnings"])
            self.assertEqual(row["status"], "indirect")

    def test_motion_id(self):
        a = LINE + "*BOUNDARY_PRESCRIBED_MOTION_SET_ID\n55,test\n5,2,0,10,1,0,2,1\n*SET_NODE_LIST\n5\n1,2\n"
        row, = review(a, a.replace("5,2,0", "5,1,2"))["records"]
        self.assertEqual(row["id"], 55)
        self.assertEqual(row["fields"], {"dof":[2,1], "vad":[0,2]})
        self.assertFalse(row["warnings"])

    def test_generated_support(self):
        card = "*BOUNDARY_SPC_SET\n5,0,1\n"
        a = card + "*SET_NODE_LIST_GENERATE\n5\n1,25\n"
        row, = review(a, a.replace("1,25", "1,10"))["records"]
        self.assertEqual(row["sets"]["nsid"]["lost"], 15)
        self.assertEqual(len(row["sets"]["nsid"]["lost_examples"]), 10)
        for b in (card, a.replace("1,25","1,500000"), a + "*SET_NODE_LIST\n5\n1,2\n"):
            row, = review(a, b)["records"]
            self.assertTrue(row["warnings"])
            self.assertNotIn("lost", row["sets"]["nsid"])
            self.assertEqual(row["status"], "indirect")

    def test_segment_and_shell_sets(self):
        setup = LINE + "*LOAD_SEGMENT_SET\n5,10,1\n*LOAD_SHELL_SET\n6,10,2\n"
        a = setup + "*SET_SEGMENT\n5\n1,2,3,4\n*SET_SHELL_LIST\n6\n2,3,4\n"
        rows = review(a, a.replace("2,3,4", "2,3,5"))["records"]
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertEqual(row["status"], "indirect")
            self.assertEqual(next(iter(row["sets"].values()))["lost"], 1)

    def test_unparsed(self):
        r = review("*LOAD_UNKNOWN\n1\n", "*LOAD_UNKNOWN\n2\n")
        self.assertEqual(r["skipped"]["candidate"], {"LOAD_UNKNOWN":1})
        self.assertFalse(r["records"])

    def test_repeated_load(self):
        card = "*LOAD_NODE_POINT\n1,3,10,1\n"
        row, = review(LINE + card, LINE + card*2)["records"]
        self.assertEqual(row["status"], "added")
        self.assertEqual(row["context"]["nid"], 1)

    def test_velocity_and_wall_exclusions(self):
        a = ("*SET_NODE_LIST\n5\n1,2\n*SET_NODE_LIST\n6\n2\n"
             "*INITIAL_VELOCITY\n5,6\n1,0,0\n"
             "*RIGIDWALL_PLANAR_MOVING_ID\n7,wall\n5,6\n0,0,0,1,0,0,0.1\n1,3\n")
        rows = review(a, a.replace("6\n2\n", "6\n1\n"))["records"]
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertEqual(row["sets"]["nsidex"]["lost_examples"], [2])
            self.assertEqual(row["sets"]["nsid"]["lost"], 0)

    def test_all_examples(self):
        for base in EX.parent.glob("*/base.k"):
            revised = base.with_name("revised.k")
            if revised.exists():
                with self.subTest(folder=base.parent.name):
                    json.dumps(compare(base, revised, loads=True)["loads"], allow_nan=False)
