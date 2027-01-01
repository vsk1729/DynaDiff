"""Original synthetic part registration cases."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dynadiff import compare
from dynadiff_alignment import gaps, transform
from dynadiff_mass import cross, dot
from dynadiff_report import render

EX = Path(__file__).resolve().parents[1]/"examples"/"alignment"
A, B = EX/"base.k", EX/"revised.k"
TRI = "*PART\nTest\n1,1,2\n*NODE\n1,0,0,0\n2,7,0,0\n3,1,3,0\n*ELEMENT_SHELL\n1,1,1,2,3,3\n"


def review(old, new, tol=1e-6):
    with TemporaryDirectory() as tmp:
        a, b = Path(tmp)/"old.k", Path(tmp)/"new.k"
        for path, data in ((a,old), (b,new)):
            path.write_text("*KEYWORD\n"+data+"*END\n", encoding="utf8")
        return compare(a,b,align_parts=tol)["alignment"]


class AlignmentTests(unittest.TestCase):
    def test_rigid_and_remesh(self):
        r = compare(A,B,align_parts=0.001)["alignment"]
        self.assertEqual(r["counts"], {"rigid":1, "remesh candidate":1})
        gusset, flange = r["records"]
        self.assertEqual((gusset["baseline"], gusset["candidate"]), (10,110))
        self.assertEqual(gusset["edits"], {"mid":[30,31]})
        self.assertEqual(flange["nodes"], [4,5])
        self.assertEqual(flange["elements"], [1,4])
        self.assertEqual(flange["areas"], [30,30])
        self.assertEqual(flange["samples"], 33)
        for row in (gusset,flange):
            self.assertAlmostEqual(row["degrees"], 90)
            self.assertLess(row["maximum"], 1e-12)
            self.assertLessEqual(row["rms"], row["maximum"])
            x,y,z = row["rotation"]
            self.assertAlmostEqual(dot(cross(x,y),z), 1)
        p = transform(gusset["rotation"], gusset["translation"], (1,3,0))
        for v, target in zip(p,(9,3,5)):
            self.assertAlmostEqual(v,target)

    def test_inverse(self):
        r = compare(B,A,align_parts=0.001)["alignment"]
        self.assertEqual(r["counts"], {"rigid":1, "remesh candidate":1})
        self.assertEqual(r["records"][1]["elements"], [4,1])

    def test_opt_in_and_independent(self):
        plain = compare(A,B,match=True)
        self.assertNotIn("alignment", plain)
        aligned = compare(A,B,match=True,align_parts=0.001)
        self.assertEqual(plain["changes"], aligned["changes"])
        self.assertEqual(plain["match"], aligned["match"])
        aligned["alignment"]["records"][0]["edits"]["title"] = ["</script><bad>", "x"]
        page = render(aligned,A,B,0)
        self.assertIn('id="alignPanel"', page)
        self.assertNotIn("</script><bad>",page)

    def test_invalid_tolerance(self):
        for tol in (True, 0, -1, float("nan"), float("inf")):
            with self.assertRaisesRegex(ValueError,"alignment tolerance"):
                review(TRI,TRI,tol)

    def test_duplicate_parts_both_directions(self):
        other = TRI+"*PART\nCopy\n2,1,2\n*ELEMENT_SHELL\n2,2,1,2,3,3\n"
        for a,b in ((TRI,other),(other,TRI)):
            r = review(a,b)
            self.assertEqual(r["counts"], {"ambiguous":3})
            self.assertIn([1,2], [row["alternatives"] for row in r["records"]])

    def test_symmetric(self):
        square = TRI.replace("7,0,0","2,0,0").replace("1,3,0","2,2,0\n4,0,2,0").replace("2,3,3","2,3,4")
        self.assertEqual(review(square,square)["counts"], {"ambiguous":2})

    def test_no_scaling(self):
        self.assertEqual(review(TRI,TRI.replace("7,0,0","8,0,0"))["counts"], {"unmatched":2})

    def test_distorted_interior(self):
        new = B.read_text().replace("18,14,6,3","18,14,6.05,3")
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"b.k"
            path.write_text(new)
            self.assertEqual(compare(A,path,align_parts=0.001)["alignment"]["counts"],
                             {"rigid":1,"unmatched":2})

    def test_missing_and_degenerate(self):
        for data in (TRI.replace("3,1,3,0\n",""), TRI.replace("3,1,3,0","3,1,0,0")):
            self.assertEqual(review(data,TRI)["counts"], {"unresolved":1,"unmatched":1})

    def test_distance_gate(self):
        tri = [((0,0,0),(1,0,0),(0,1,0))]
        self.assertEqual(gaps([(0.25,0.25,0.01)],tri,0.01),[0.01])
        self.assertIsNone(gaps([(0.25,0.25,0.011)],tri,0.01))

    def test_spatial_beam_assembly_and_reflection(self):
        model = TRI.split("*ELEMENT_SHELL")[0]+"4,2,1,4\n*ELEMENT_BEAM\n1,1,1,2\n2,1,2,3\n3,1,3,4\n"
        self.assertEqual(review(model,model)["counts"], {"rigid":1})
        self.assertEqual(review(model,model.replace("2,1,4","2,1,-4"))["counts"], {"unmatched":2})

    def test_no_supported_mesh(self):
        nodes = "*NODE\n1,0,0,0\n"
        self.assertEqual(review(nodes,nodes)["records"], [])

    def test_solid_registration(self):
        solid = TRI.split("*ELEMENT_SHELL")[0]+"4,2,1,4\n*ELEMENT_SOLID\n1,1,1,2,3,4,4,4,4,4\n"
        self.assertEqual(review(solid,solid)["counts"], {"rigid":1})
