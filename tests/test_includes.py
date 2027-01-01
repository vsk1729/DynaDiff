"""Synthetic MIT include graphs. Never read external model files."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dynadiff import compare, main
from dynadiff_report import render

EX = Path(__file__).resolve().parents[1] / "examples"
A, B = EX / "includes/base/main.k", EX / "includes/revised/main.k"
NODE = "*NODE\n1,0,0,0\n"
INC = "*INCLUDE\n"


def files(result):
    return {r["path"]:r for r in result["includes"]["files"]}


class IncludeTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def write(self, folder, contents):
        for name, data in contents.items():
            path = self.root / folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(data, encoding="utf8")
        return self.root / folder / "main.k"

    def review(self, a, b):
        return compare(self.write("a", a), self.write("b", b), includes=True)

    def test_fixture(self):
        plain = compare(A,B)
        self.assertNotIn("includes", plain)
        result = compare(A,B, includes=True, geometry=True, risk=True)
        self.assertEqual(result["changes"], plain["changes"])
        r = json.loads(json.dumps(result["includes"], allow_nan=False))
        self.assertEqual(r["counts"], dict(modified=3, added=1, removed=1, indirect=2))
        self.assertEqual(r["moves"], [dict(baseline="sections.k", candidate="properties.k",
                                          count=1, examples=["SECTION_SHELL 20"])])
        self.assertEqual(files(result)["steel.k"]["tags"], ["parents", "content"])
        self.assertEqual(files(result)["mesh.k"]["routes"]["candidate"]["via"], "parts.k")
        self.assertEqual(files(result)["parts.k"]["tags"], ["dependencies"])
        self.assertEqual(result["audit"]["candidate"]["includes"][-1]["line"], 2)
        self.assertIn('id="incPanel"', render(result,A,B,0))
        self.assertNotIn('id="incPanel"', render(plain,A,B,0))

    def test_root_name_and_line_changes(self):
        a = self.write("a", {"main.k":NODE + INC+"nodes.k\n", "nodes.k":"$ empty\n"})
        b = self.write("b", {"new.k":"$ note\n"+a.read_text(), "nodes.k":"$ note\n"}).with_name("new.k")
        result = compare(a,b,includes=True)
        self.assertFalse(result["includes"]["changed"])
        self.assertNotIn(str(self.root), json.dumps(result))

    def test_order_and_exit(self):
        common = {"a.k":NODE, "b.k":"*NODE\n2,1,2,3\n"}
        a,b = [self.write(k, dict(common, **{"main.k":INC+order}))
               for k,order in (("a","a.k\nb.k\n"), ("b","b.k\na.k\n"))]
        self.assertEqual(files(compare(a,b,includes=True))["."]["tags"], ["order"])
        with redirect_stdout(StringIO()):
            self.assertEqual(main([str(a), str(b)]), 0)
            self.assertEqual(main([str(a), str(b), "--includes"]), 1)
            self.assertEqual(main([str(a), str(a), "--includes"]), 0)

    def test_repeated_edges(self):
        a = {"main.k":NODE+INC+"empty.k\n", "empty.k":"$ nothing"}
        b = dict(a)
        b["main.k"] += "empty.k\n"
        rows = files(self.review(a,b))
        self.assertEqual(rows["empty.k"]["candidate"]["parents"], [".","."])
        self.assertIn("parents", rows["empty.k"]["tags"])

    def test_move_without_edits(self):
        a = {"main.k":INC+"a.k\nb.k\n","a.k":NODE,"b.k":"$ empty"}
        b = {"main.k":a["main.k"],"a.k":"$ empty","b.k":NODE}
        result = self.review(a,b)
        self.assertFalse(result["changes"])
        self.assertEqual(files(result)["a.k"]["tags"], ["ownership"])
        self.assertEqual(files(result)["."]["status"], "indirect")
        self.assertEqual(result["includes"]["moves"][0]["examples"], ["NODE 1"])

    def test_paths(self):
        a = {"main.k":INC+"sub/setup.k\n", "sub/setup.k":"*INCLUDE_PATH_RELATIVE\nlib\n"+INC+"x.k\n",
             "sub/lib/x.k":NODE}
        b = dict(a)
        b["sub/setup.k"] = "*INCLUDE_PATH\nsub/lib\n"+INC+"x.k\n"
        result = self.review(a,b)
        self.assertEqual(files(result)["sub/setup.k"]["tags"], ["search paths"])
        self.assertEqual(files(result)["sub/lib/x.k"]["status"], "unchanged")

    def test_transitive_curve_dependency(self):
        a = {"main.k":INC+"load.k\ncurve.k\n", "load.k":"*LOAD_NODE_POINT\n1,1,10,1\n",
             "curve.k":"*DEFINE_CURVE\n10\n0,0\n1,2\n"}
        b = dict(a)
        b["curve.k"] = a["curve.k"].replace("1,2", "1,3")
        result = self.review(a,b)
        self.assertEqual(files(result)["load.k"]["routes"]["candidate"],
                         {"relation":"references","via":"curve.k"})
        self.assertEqual(files(result)["."]["status"], "indirect")

    def test_node_links_and_unresolved_part(self):
        a = {"main.k":INC+"nodes.k\nmesh.k\n",
             "nodes.k":NODE+"2,1,0,0\n3,1,1,0\n4,0,1,0\n",
             "mesh.k":"*ELEMENT_SHELL\n10,5,1,2,3,4\n"}
        r = self.review(a,a)["includes"]
        edge, = r["dependencies"]
        self.assertEqual(edge["baseline"]["count"], 4)
        self.assertEqual(edge["group"], "NODE")
        self.assertEqual(r["unresolved"]["baseline"], {"PART":1})
        self.assertFalse(r["changed"])

    def test_unexpanded(self):
        a = {"main.k":NODE+"*INCLUDE_UNKNOWN\nfile.k\n"}
        self.assertEqual(self.review(a,a)["includes"]["unsupported"]["baseline"], ["INCLUDE_UNKNOWN"])

    def test_invalid_graphs(self):
        for target, message in [("main.k","cyclic"), ("absent.k","missing file"), ("../x.k","outside deck")]:
            with self.assertRaisesRegex(ValueError,message):
                self.review({"main.k":INC+target+"\n"}, {"main.k":NODE})

    def test_existing_examples(self):
        for base in EX.glob("*/base.k"):
            revised = base.with_name("revised.k")
            if revised.exists():
                with self.subTest(folder=base.parent.name):
                    result = compare(base, revised, includes=True)
                    json.dumps(result["includes"], allow_nan=False)
