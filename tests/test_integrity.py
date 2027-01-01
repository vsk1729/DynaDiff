"""Original MIT synthetic integrity fragments."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dynadiff import compare
from dynadiff_report import render

EX = Path(__file__).resolve().parents[1]/"examples/integrity"
A,B = EX/"base.k", EX/"revised.k"
NODES = "*NODE\n" + "".join(f"{i},{i},0,0\n" for i in range(1,9))
PART = "*PART\nTest\n10,1,30\n*SECTION_SHELL\n1,2\n1,1,1,1\n*MAT_001\n30,1,100,0.3\n"
SHELLS = "*ELEMENT_SHELL\n101,10,1,2,3,4\n102,10,5,6,7,8\n"


def inspect(a,b=None,**kwargs):
    with TemporaryDirectory() as folder:
        paths = Path(folder)/"a.k",Path(folder)/"b.k"
        for path,data in zip(paths,(a,a if b is None else b)):
            path.write_text("*KEYWORD\n"+data+"*END\n", encoding="utf8")
        return compare(*paths,integrity=True,**kwargs)["integrity"]


class Integrity(unittest.TestCase):
    def test_fixture_and_opt_in(self):
        r=compare(A,B, integrity=True)
        json.dumps(r,allow_nan=False)
        q=r.pop("integrity")
        self.assertEqual(r,compare(A,B))
        self.assertEqual(q["counts"],{"new":5,"resolved":1})
        self.assertEqual(q["checks"]["new"],{"missing reference":2,"duplicate connectivity":1,"mesh orphan":2})
        self.assertEqual(q["baseline"]["component_count"],1)
        self.assertEqual(q["candidate"]["component_count"],2)
        self.assertEqual(q["splits"],1)
        self.assertEqual(q["topology"][0]["component"]["elements"],4)
        self.assertEqual({r["value"] for r in q["records"] if r["status"]=="resolved"},{99})
        self.assertEqual(compare(B,A,integrity=True)["integrity"]["merges"],1)

    def test_stable_identity_across_source_line_changes(self):
        r=inspect(NODES+SHELLS,"$ Comment\n"+NODES+SHELLS)
        self.assertEqual(r["counts"],{"existing":2})
        self.assertNotEqual(r["records"][0]["baseline"],r["records"][0]["candidate"])

    def test_missing_node_not_a_bridge(self):
        q=inspect(NODES+PART+SHELLS.replace(",4\n",",99\n").replace(",8\n",",99\n"))
        self.assertEqual(q["candidate"]["component_count"],2)
        self.assertEqual(q["candidate"]["checks"],{"missing reference":2,"mesh orphan":2})

    def test_beam_orientation(self):
        r=inspect(NODES+PART+"*ELEMENT_BEAM\n1,10,1,2,5\n2,10,3,4,5\n")
        self.assertEqual(r["candidate"]["component_count"],2)
        self.assertEqual({x["id"] for x in r["records"]},{6,7,8})

    def test_triangle_duplicate_group(self):
        r=inspect(NODES+PART+"*ELEMENT_SHELL\n5,10,1,2,3,3\n3,10,3,2,1,0\n4,10,1,3,2\n")
        self.assertEqual({(x["id"],x["value"]) for x in r["records"] if x["check"]=="duplicate connectivity"},
                         {(5,3),(4,3)})

    def test_solid_and_beam_bridge(self):
        q=inspect(NODES+PART+SHELLS+"*ELEMENT_SOLID\n10,10,1,2,3,4,5,6,7,8\n"+
                  "*ELEMENT_BEAM\n11,10,2,5\n")
        self.assertEqual(q["candidate"]["component_count"],1)
        self.assertEqual(q["candidate"]["components"][0]["elements"],4)

    def test_generated_sets_segments_and_contact(self):
        text=NODES+PART+SHELLS+"""*SET_NODE_LIST_GENERATE
40
7,9
*SET_SEGMENT
42
1,2,3,11
*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID
50,Test
42,99,0,2
0.2,0.1
1,1
*BOUNDARY_SPC_SET
40,0,1,1
"""
        r=inspect(text)
        self.assertEqual({(x["target"],x["value"]) for x in r["records"]},
                         {("NODE",9),("NODE",11),("SET_PART_LIST",99)})

    def test_extension_does_not_define_material(self):
        model=PART.split("*MAT_001")[0]+"*MAT_ADD_DAMAGE_GISSMO\n30,1,1,90\n"
        q=inspect(model)
        self.assertIn(("PART","MID",30),{(x["kind"],x["target"],x["value"]) for x in q["records"]})

    def test_table_references(self):
        model="*MAT_024\n30,1,2,.3\n0,0,8\n*DEFINE_TABLE\n8\n0.1,12\n10,14\n*DEFINE_CURVE\n12\n0,0\n1,1\n"
        q=inspect(model)
        self.assertEqual([(r["target"],r["value"]) for r in q["records"]],[("DEFINE_CURVE",14)])

    def test_unresolved_and_fallback(self):
        q=inspect(NODES+"*SET_NODE_LIST_GENERATE\n10\n1,999999999\n*UNKNOWN_SYNTHETIC\n1,2\n")
        self.assertEqual(sum(q["candidate"]["skipped"].values()),2)

    def test_bound_and_preview_independence(self):
        q=compare(A,B,integrity_limit=1,geometry=True,preview_limit=1)["integrity"]
        self.assertEqual(len(q["records"]),1)
        self.assertEqual(q["records"][0]["status"],"new")
        self.assertEqual(q["omitted"],5)
        self.assertEqual(q["candidate"]["component_count"],2)
        self.assertEqual(len(compare(A,B,integrity_limit=0)["integrity"]["records"]),6)
        with self.assertRaises(ValueError):
            compare(A,B,integrity_limit=-1)

    def test_combined_html(self):
        r=compare(A,B,geometry=True,integrity=True,quality=True,impact=True,timestep=True)
        r["integrity"]["records"][0]["candidate"]="</script><script>alert(1)"
        html=render(r,A,B,0)
        self.assertIn('id="integrityPanel"',html)
        self.assertNotIn('</script><script>alert(1)',html)
