"""Synthetic regression cases for explicit reverse references."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dynadiff import compare, main
from dynadiff_report import render

EX = Path(__file__).resolve().parents[1] / "examples"
A, B = EX/"impact/base.k", EX/"impact/revised.k"


def trace(a, b):
    with TemporaryDirectory() as folder:
        x, y = Path(folder)/"a.k", Path(folder)/"b.k"
        x.write_text(a)
        y.write_text(b)
        return compare(x, y, impact=True)["impact"]


def root(result, kind):
    return next(item for item in result["roots"] if item["kind"] == kind)


class ImpactTests(unittest.TestCase):
    def test_curve_to_material_to_contact(self):
        report = compare(A, B, impact=True)
        impact = report.pop("impact")
        self.assertEqual(report, compare(A, B))
        self.assertEqual(impact["untraced"], 0)
        for side in ("baseline", "candidate"):
            curve = root(impact, "DEFINE_CURVE")[side]
            self.assertEqual(curve["pids"], [10, 20])
            self.assertEqual(curve["elements"], 71)
            self.assertEqual(root(impact, "MAT_024")[side]["elements"], 71)
            self.assertEqual(root(impact, "SECTION_SHELL")[side]["elements"], 14)
            self.assertEqual(impact["summary"][side]["elements"], 85)
            self.assertEqual(curve["links"][0]["field"], "lcss")
            refs = [link for link in curve["links"] if link["kind"].startswith("CONTACT_")]
            self.assertEqual({tuple(link["via"]) for link in refs},
                             {("PART", 20), ("SET_PART_LIST", 90)})
            self.assertTrue(all(link["source"].startswith("assembly.k:") for link in refs))
            self.assertEqual(len(impact["summary"][side]["parts"][0]["sample"]), 5)

    def test_full_counts_ignore_preview_limit(self):
        result = compare(A, B, impact=True, geometry=True, preview_limit=1)
        self.assertEqual(result["impact"]["summary"]["baseline"]["elements"], 85)
        self.assertEqual(len(result["scene"]["items"]), 1)
        self.assertEqual(result["scene"]["warnings"]["omitted"], 84)

    def test_node_set_consumers_and_damage(self):
        result = compare(EX/"crash/base.k", EX/"crash/revised.k", impact=True)["impact"]
        nodes = root(result, "SET_NODE_LIST")["baseline"]
        self.assertEqual(nodes["pids"], [])
        self.assertEqual({link["kind"] for link in nodes["links"]},
                         {"BOUNDARY_SPC_SET", "CONSTRAINED_NODAL_RIGID_BODY", "RIGIDWALL_PLANAR"})
        self.assertEqual(root(result, "MAT_ADD_DAMAGE_GISSMO")["candidate"]["pids"], [10])
        self.assertGreater(result["untraced"], 0)

    def test_pid_reassignment_and_removal(self):
        a = """*MAT_001
7,1,2,0.3
*PART
Tab
5,7,7
*ELEMENT_BEAM
8,5,1,2
"""
        b = a.replace("7,1,2", "7,1,3").replace("5,7,7", "5,7,9")
        mat = root(trace(a, b), "MAT_001")
        self.assertEqual(mat["baseline"]["pids"], [5])
        self.assertEqual(mat["candidate"]["pids"], [])
        removed = root(trace(a, "*NODE\n1,0,0,0\n"), "MAT_001")
        self.assertIsNone(removed["candidate"])
        self.assertEqual(removed["baseline"]["elements"], 1)

    def test_contact_type_disambiguates_equal_ids(self):
        a = """*SET_NODE_LIST
5
1,2
*SET_PART_LIST
5
7
*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID
20,test
5,5,2,3
0.18,0.12
1,1
*LOAD_NODE_SET
5,1,42,1
*CONSTRAINED_EXTRA_NODES_SET
7,5,0
"""
        changes = trace(a, a.replace("1,2\n*", "1,3\n*").replace("\n7\n", "\n8\n"))
        parts = root(changes, "SET_PART_LIST")
        self.assertEqual(parts["baseline"]["pids"], [7])
        self.assertEqual(parts["candidate"]["pids"], [8])
        self.assertEqual([x["field"] for x in parts["baseline"]["links"]], ["surfa"])
        refs = root(changes, "SET_NODE_LIST")["baseline"]["links"]
        self.assertEqual({x["kind"] for x in refs}, {"LOAD_NODE_SET", "CONSTRAINED_EXTRA_NODES_SET"})

    def test_weld_uses_real_element_kind(self):
        data = """*PART
Weld
1,2,30
*MAT_100
30,1,200,0.3,300
*ELEMENT_BEAM
4,1,1,2
*ELEMENT_SOLID
5,1,1,2,3,4,5,6,7,8
"""
        result = trace(data, data.replace("200", "300"))
        self.assertEqual(result["summary"]["candidate"]["parts"][0]["counts"],
                         {"ELEMENT_BEAM": 1, "ELEMENT_SOLID": 1})

    def test_fallback_is_not_an_edge(self):
        result = trace("*ODD_CARD\n1,2\n", "*ODD_CARD\n1,3\n")
        self.assertEqual(result["roots"], [])
        self.assertEqual(result["untraced"], 1)

    def test_no_geometry_and_cli_json(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main([str(A), str(B), "--impact", "--json"]), 1)
        result = json.loads(out.getvalue())
        self.assertEqual(result["impact"]["summary"]["candidate"]["elements"], 85)
        self.assertNotIn("scene", result)
        html = render(result, A, B, 0)
        self.assertIn("Engineering change impact", html)
        self.assertNotIn('id="meshData"', html)
