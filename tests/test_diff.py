import io
from contextlib import redirect_stderr, redirect_stdout
import json
from pathlib import Path
import tempfile
import unittest

from dynadiff import compare, main


class Comparison(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.a, self.b = self.root / "a.k", self.root / "b.key"

    def decks(self, a, b):
        self.a.write_text(a, encoding="utf8")
        self.b.write_text(b, encoding="utf8")
        return self.a, self.b

    def test_reordered(self):
        paths = self.decks("*NODE\n1,1,0,0\n2,2,0,0",
                           "$ comment\n*node\n2,2.0,0,0\n1,1D0,0,0 $ end")
        self.assertFalse(compare(*paths)["changes"])

    def test_fixed_width(self):
        node = f"{12345678:8}{-123456789012345:16}{0:16}{0:16}"
        shell = "".join(f"{i:8}" for i in range(10000000, 10000006))
        paths = self.decks(f"*NODE\n{node}\n*ELEMENT_SHELL\n{shell}",
                           "*NODE\n12345678,-123456789012345,0,0\n*ELEMENT_SHELL\n"
                           "10000000,10000001,10000002,10000003,10000004,10000005")
        self.assertEqual(compare(*paths)["changes"], [])

    def test_tolerance(self):
        paths = self.decks("*NODE\n1,0,0,0", "*NODE\n1,0,0,0.001")
        self.assertFalse(compare(*paths, tol=.001)["changes"])
        self.assertEqual(compare(*paths)["changes"][0]["fields"], {"z": [0, .001]})

    def test_shell(self):
        paths = self.decks("*ELEMENT_SHELL\n1,2,3,4,5,6", "*ELEMENT_SHELL\n1,7,3,4,5,8")
        self.assertEqual(compare(*paths)["changes"][0]["fields"], {"pid":[2,7], "n4":[6,8]})

    def test_nested_include(self):
        (self.root / "sub").mkdir()
        (self.root / "sub/i.k").write_text("*INCLUDE\nn.k")
        (self.root / "sub/n.k").write_text("*NODE\n1,0,0,0")
        paths = self.decks("*INCLUDE\nsub/i.k", "*NODE\n2,0,0,0")
        changes = compare(*paths)["changes"]
        self.assertEqual([c["status"] for c in changes], ["removed", "added"])
        self.assertTrue(changes[0]["baseline"].endswith("n.k:2"))

    def test_invalid(self):
        for bad in ["*INCLUDE\na.k", "*NODE\n1,2", "*NODE\n1,2,3,4\n1,2,3,4",
                    "*INCLUDE\nmissing.k", "*NODE\n1,NaN,2,3", "*PART\nRail"]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                compare(*self.decks(bad, "*NODE\n1,2,3,4"))

    def test_cli(self):
        self.decks("*NODE\n1,0,0,0\n*MAT_999\n1,2", "*NODE\n1,0,0,0")
        args = [str(self.a), str(self.b)]
        stream = io.StringIO()
        with redirect_stdout(stream), redirect_stderr(io.StringIO()):
            self.assertEqual(main(args + ["--json"]), 1)
            self.assertEqual(json.loads(stream.getvalue())["skipped"]["baseline"], {"*MAT_999": 1})
            self.assertEqual(main(args + ["--strict"]), 2)
            with self.assertRaises(SystemExit):
                main(args + ["--tol", "-1"])

    def test_example(self):
        base = Path(__file__).resolve().parents[1] / "examples"
        report = compare(base / "baseline.k", base / "modified.k")
        node, part, section = report["changes"]
        self.assertEqual(part["fields"]["mid"], [30,31])
        self.assertEqual(section["fields"]["t1"], [1.2,1.5])
        self.assertEqual(node["id"], 3)
