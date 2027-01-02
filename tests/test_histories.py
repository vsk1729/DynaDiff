"""Original synthetic ASCII records only."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest

from dynadiff import main
from dynadiff_histories import compare_histories

ROOT = Path(__file__).resolve().parents[1]/"examples"/"histories"
A, B = ROOT/"base", ROOT/"revised"


class HistoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name)/"RCFORC.txt"

    def compare(self, before, after):
        other = self.file.with_name("rcforc")
        self.file.write_text(before)
        other.write_text(after)
        return compare_histories(self.file, other)["rows"]

    def test_triangles(self):
        node, front, back, section = compare_histories(A, B)["rows"]
        self.assertEqual(node["metrics"]["X"], dict(peak=[-24,-30,-6], time=[16,20,4]))
        self.assertEqual(node["curves"]["X"]["peak"]["delta"], -12)
        self.assertEqual(front["metrics"]["X"]["impulse"], [1600,1920,320])
        self.assertEqual(back["metrics"]["X"]["impulse"], [-1600,-1920,-320])
        self.assertEqual(section["metrics"]["X"]["impulse"], [1200,1440,240])
        self.assertNotIn("impulse", section["metrics"]["Resultant"])

    def test_interpolated_edges_side_alias_and_tie(self):
        row, = self.compare("slave 9 time 0 x -4 y 0 z 0\nslave 9 time 4 x 4 y 0 z 0",
                            "SURFA 9 time=1 x=3 y=4 z=0\nSURFA 9 time 3 x 3 y 4 z 0")
        self.assertEqual(row["window"], [1,3])
        self.assertEqual(row["metrics"]["X"]["impulse"], [0,6,6])
        self.assertEqual(row["metrics"]["X"]["peak"], [-2,3,5])
        self.assertEqual(row["metrics"]["Resultant"]["peak"][1], 5)

    def test_no_extrapolation(self):
        line = "master 5 time 1 x 1 y 0 z 0"
        self.assertNotIn("impulse", self.compare(line, line)[0]["metrics"]["X"])
        self.assertFalse(self.compare(line, line.replace("time 1","time 2"))[0]["metrics"])

    def test_incomplete_and_removed(self):
        one = "slave 1 time 0 x 1 y 2 z 3\n"
        two = "slave 2 time 1 x 0 y 0 z 0\n"
        a, b = self.compare(one+two, one)
        self.assertEqual(a["note"], "Incomplete history")
        self.assertEqual(a["metrics"], {})
        self.assertEqual(b["status"], "removed")

    def test_rotation_is_skipped(self):
        f = self.file.with_name("nodout")
        f.write_text("step 1 (at time 1D-02)\nnodal point x-accl y-accl z-accl\n"
                     "7 3.0E+00-4.0E+00 0\nnodal point x-rot y-rot z-rot\n7 99 99 99")
        self.assertEqual(compare_histories(f,f)["rows"][0]["metrics"]["Resultant"]["peak"], [5,5,0])

    def test_bad_input(self):
        line = "master 1 time 1 x 0 y 1 z 2\n"
        for bad in (line+line, line.replace("z 2","z NaN"), "bad", line.replace("y 1","")):
            with self.assertRaises(ValueError):
                self.compare(line, bad)
        with self.assertRaises(ValueError):
            compare_histories(A/"rcforc", A/"nodout")
        with self.assertRaises(ValueError):
            compare_histories(A, A, -1)

    def test_cli(self):
        with redirect_stdout(StringIO()) as stdout:
            self.assertEqual(main(["--histories",str(A),str(B),"--history-limit","1","--json"]),1)
        data = json.loads(stdout.getvalue())["histories"]
        self.assertEqual(data["omitted"],3)
        self.assertNotIn("curves", data["rows"][-1])
        self.assertTrue(data["rows"][-1]["metrics"])
        with redirect_stdout(StringIO()):
            self.assertEqual(main(["--histories",str(A),str(A)]),0)
