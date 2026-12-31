"""Original synthetic mesh checks for the offline report."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dynadiff import compare, expand, main, read_deck
from dynadiff_report import render
from dynadiff_view import build_scene

ROOT = Path(__file__).resolve().parents[1] / "examples/view"
A, B = ROOT / "base.k", ROOT / "revised.k"


class ViewTests(unittest.TestCase):
    def test_rail(self):
        report = compare(A, B, geometry=True)
        scene = report.pop("scene")
        self.assertEqual(report, compare(A, B))
        self.assertEqual(scene["warnings"], {})
        self.assertEqual(len(scene["vectors"]), 4)
        self.assertEqual(scene["vectors"][0]["distance"], 12)
        by_id = {e["id"]: e for e in scene["items"]}
        self.assertEqual(by_id[701]["old"]["pid"], 20)
        self.assertIsNone(by_id[701]["new"])
        self.assertEqual(by_id[701]["flags"], ["removed"])
        self.assertEqual(by_id[801]["flags"], ["added"])
        self.assertEqual(by_id[1042]["flags"], ["modified"])
        self.assertEqual(sum("thickness" in e["flags"] for e in by_id.values()), 14)
        self.assertEqual(by_id[1080]["old"]["t"], [1.2]*4)
        self.assertNotEqual(by_id[1080]["new"]["t"], [1.2]*4)

    def test_tolerance(self):
        scene = compare(A, B, tol=100, geometry=True)["scene"]
        self.assertFalse(scene["vectors"])
        self.assertFalse(any("modified" in e["flags"] for e in scene["items"]))

    def test_limit_prioritizes_edits(self):
        scene = build_scene(read_deck(A)[0], read_deck(B)[0],
                            compare(A, B)["changes"], expand, limit=1)
        self.assertEqual(scene["warnings"], {"omitted": 85, "vectors omitted": 3})
        self.assertEqual(len(scene["items"]), 1)
        self.assertEqual(scene["items"][0]["flags"], ["modified"])

    def pair(self, a, b):
        with TemporaryDirectory() as folder:
            x, y = Path(folder)/"x.k", Path(folder)/"y.k"
            x.write_text(a)
            y.write_text(b)
            return compare(x, y, geometry=True)

    def test_corner_override_and_title(self):
        deck = """*NODE
1,0,0,0
2,1,0,0
3,1,1,0
*PART
</script><script>bad()
5,6,7
*SECTION_SHELL
6,2
1,1,1,1
*ELEMENT_SHELL_THICKNESS
11,5,1,2,3,3
2,2,2,2
"""
        report = self.pair(deck, deck.replace("2,2,2,2", "3,2,2,2"))
        e = report["scene"]["items"][0]
        self.assertEqual(e["flags"], ["thickness"])
        self.assertEqual(e["new"]["t"], [3, 2, 2])
        self.assertNotIn("<script>bad()", render(report, A, B, 0))

    def test_solids_beams_and_missing_nodes(self):
        deck = "*NODE\n" + "".join(f"{i},0,0,{i}\n" for i in range(1, 9))
        deck += "*ELEMENT_SOLID\n11,1,1,2,3,4,5,6,7,8\n*ELEMENT_BEAM\n12,1,1,2\n13,1,1,99\n"
        scene = self.pair(deck, deck.replace("12,1,1,2", "12,1,1,3"))["scene"]
        self.assertEqual(scene["warnings"], {"unresolved": 1})
        beam, solid = scene["items"]
        self.assertEqual(beam["flags"], ["modified"])
        self.assertEqual(beam["new"]["ids"], [1, 3])
        self.assertEqual(len(solid["old"]["p"]), 8)

    def test_nested_component_sources(self):
        with TemporaryDirectory() as folder:
            base = Path(folder)
            (base/"assembly.k").write_text("*INCLUDE\nmesh.k\n*INCLUDE\nproperties.k\n")
            (base/"properties.k").write_text("*PART\nRail\n10,1,1\n")
            (base/"mesh.k").write_text("*NODE\n1,0,0,0\n2,1,0,0\n"
                                      "*ELEMENT_BEAM\n1,10,1,2\n2,11,1,2\n")
            deck = base/"root.k"
            deck.write_text("*KEYWORD\n*INCLUDE\nassembly.k\n*END\n")
            report = compare(deck, deck, geometry=True)
            files = {item["old"]["pid"]: item["old"]["file"]
                     for item in report["scene"]["items"]}
            self.assertEqual(files, {10: "properties.k", 11: "mesh.k"})
            self.assertEqual([i["depth"] for i in report["audit"]["baseline"]["includes"]],
                             [0, 1, 2, 2])

    def test_cli(self):
        with TemporaryDirectory() as folder:
            for enabled in (False, True):
                path = Path(folder)/f"{enabled}.html"
                out = io.StringIO()
                with redirect_stdout(out):
                    status = main([str(A), str(B), "--html", str(path), "--json"]
                                  + ([] if enabled else ["--no-3d"]))
                self.assertEqual(status, 1)
                self.assertNotIn("scene", json.loads(out.getvalue()))
                self.assertEqual('<canvas id="mesh"' in path.read_text(encoding="utf8"), enabled)
