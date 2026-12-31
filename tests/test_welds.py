from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dynadiff import compare
from tools.benchmark import run


class WeldElements(unittest.TestCase):
    beam = "*ELEMENT_BEAM\n41,1,10,20\n"
    links = "*PART\nWeld\n1,2,3\n*SECTION_BEAM\n2,9\n*MAT_100\n3,1,2\n"

    def diff(self, a, b):
        with TemporaryDirectory() as folder:
            left, right = Path(folder)/"a.k", Path(folder)/"b.k"
            left.write_text(a)
            right.write_text(b)
            r = compare(left, right)
            self.assertFalse(any(r["skipped"].values()))
            return r["changes"]

    def test_example(self):
        root = Path(__file__).resolve().parents[1]/"examples"
        a, b = compare(root/"weld-a.k", root/"weld-b.k")["changes"]
        self.assertEqual(a["kind"], "SPOTWELD_BEAM")
        self.assertEqual(b["kind"], "SPOTWELD_SOLID")
        self.assertEqual(a["fields"], {"n1":[1,2], "n2":[5,6]})
        self.assertEqual(b["fields"], {"n8":[8,9]})
        self.assertEqual(b["weld"], ["MAT100 + ELFORM"]*2)

    def test_ordinary_beam(self):
        a = self.beam + self.links.replace("3,1,2", "4,1,2")
        c, = self.diff(a, a.replace("10,20", "10,21"))
        self.assertEqual(c["kind"], "ELEMENT_BEAM")
        self.assertNotIn("weld", c)

    def test_mismatch(self):
        a = self.beam + self.links.replace("2,9", "2,1")
        c, = self.diff(a, a.replace("10,20", "10,21"))
        self.assertIn("review section", c["weld"][0])

    def test_reassignment(self):
        a = self.beam + self.links
        changes = self.diff(a, a.replace("1,2,3", "1,2,4"))
        self.assertEqual(len(changes), 2)
        self.assertEqual(changes[1]["fields"]["weld_mid"], [3, None])

    def test_fixed_beam_and_alias(self):
        b = "*ELEMENT_BEAM\n" + "".join(f"{i:8}" for i in [41,1,10,20])
        self.assertFalse(self.diff(self.beam + self.links, self.links.replace(
            "MAT_100", "MAT_SPOTWELD") + b))

    def test_solid_records(self):
        old = "*ELEMENT_SOLID\n1,2,1,2,3,4,5,6,7,8"
        self.assertFalse(self.diff(old, old.replace("1,2,1,", "1,2\n1,")))
        with self.assertRaises(ValueError):
            self.diff(old, "*ELEMENT_SOLID\n1,2")

    def test_added_removed(self):
        c, = self.diff(self.links, self.beam + self.links)
        self.assertEqual(c["status"], "added")
        c, = self.diff(self.beam + self.links, self.links)
        self.assertEqual(c["status"], "removed")

    def test_small_grid(self):
        self.assertEqual(run(8)["changes"], 2)

    def test_benchmark_preview(self):
        stats = run(111, html=True)
        self.assertEqual(stats["preview_shells"], 12000)
        self.assertEqual(stats["omitted_shells"], 100)
        self.assertGreater(stats["html_bytes"], 0)
