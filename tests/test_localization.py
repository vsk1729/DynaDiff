"""Candidate-only geometry links for synthetic solver observations."""
from pathlib import Path
import json
import unittest

from dynadiff import compare, expand
from dynadiff_mesh import encode_scene
from dynadiff_report import render
from dynadiff_view import build_scene

ROOT = Path(__file__).resolve().parents[1]/"examples"/"investigation"
A,B = ROOT/"base",ROOT/"revised"


def mesh():
    deck = {("NODE",i):({"x":i,"y":0,"z":0},"mesh:1") for i in range(1,5)}
    for eid in range(1,10):
        deck["ELEMENT_BEAM",eid] = ({"pid":1 if eid<8 else 2,"n1":1,"n2":2},"mesh:2")
    deck["ELEMENT_SHELL",9] = ({"pid":3,"n1":1,"n2":2,"n3":3},"mesh:3")
    return deck


def targets(*pairs):
    return dict(findings=[dict(rank=i, links=[dict(kind=k,id=n) for k,n in refs])
                          for i,refs in enumerate(pairs,1)])


class LocalizationTests(unittest.TestCase):
    def test_preview_map(self):
        report = compare(A/"model.k",B/"model.k",investigate=(A,B),geometry=True,hg_limit=5)
        scene = report["scene"]
        locations = scene["locations"]
        self.assertNotIn(2,locations)  # termination has no geometry
        self.assertEqual(locations[1],locations[4])
        self.assertEqual(scene["items"][locations[1]["indices"][0]]["kind"],"solid")
        self.assertEqual(scene["items"][locations[3]["indices"][0]]["new"]["pid"],20)
        metadata,_ = encode_scene(scene)
        self.assertEqual(metadata["locations"],locations)
        html = render(report,A,B,0)
        data = json.loads(html.split('id="data">')[1].split("</script>")[0])
        self.assertEqual(data["scene"]["locations"]["1"]["indices"],[0])

    def test_typed_priority_and_coverage(self):
        a,b = mesh(),mesh()
        b["ELEMENT_BEAM",1][0]["n2"] = 3
        refs = targets([("ELEMENT_SHELL",9),("PART",3)], [("ELEMENT_BEAM",9)], [("PART",1)], [("PART",2)])
        scene = build_scene(a,b,[],expand,limit=3,investigation=refs)
        self.assertEqual([(e["kind"],e["id"]) for e in scene["items"]],[("shell",9),("beam",9),("beam",1)])
        self.assertEqual(scene["locations"][3],dict(total=7,indices=[2]))
        self.assertEqual(scene["locations"][4],dict(total=2,indices=[1]))
        self.assertEqual(scene["warnings"]["omitted"],7)
        tiny = build_scene(a,b,[],expand,limit=1,investigation=refs)
        self.assertEqual(tiny["locations"][2],dict(total=1,indices=[]))
        self.assertEqual(tiny["warnings"]["omitted"],9)

    def test_part_sampling_and_unresolved(self):
        a,b = mesh(),mesh()
        b["ELEMENT_BEAM",1][0]["n2"] = 88
        refs = targets([("PART",1)],[("PART",2)])
        s = build_scene(a,b,[],expand,limit=2,investigation=refs)
        self.assertEqual([e["id"] for e in s["items"]],[2,8])
        self.assertEqual(s["warnings"],{"omitted":7,"unresolved":1})
        self.assertEqual(s["locations"][1]["total"],7)

    def test_removed_and_mismatched_parts(self):
        a,b = mesh(),mesh()
        del b["ELEMENT_BEAM",8]
        b["ELEMENT_BEAM",9][0]["pid"]=1
        refs = targets([("PART",2)],[],[("MAT_024",3)])
        self.assertNotIn("locations",build_scene(a,b,[],expand,investigation=refs))

    def test_no_geometry(self):
        r = compare(A/"model.k",B/"model.k",investigate=(A,B))
        self.assertNotIn("scene",r)
        self.assertNotIn('id="meshData"',render(r,A,B,0))

    def test_generated_rail(self):
        from examples.localization_demo import generate
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/"rail"
            generate(folder)
            a,b = folder/"base",folder/"revised"
            data = compare(a/"model.k",b/"model.k",investigate=(a,b),hg_limit=5,geometry=True)
            s = data["scene"]
            self.assertEqual(len(s["items"]),78)
            self.assertEqual(s["locations"][1]["indices"],[0])
            self.assertEqual(s["items"][0]["id"],101)
            self.assertEqual(len(s["locations"][3]["indices"]),39)
            self.assertEqual(data["investigation"]["findings"][0]["initial_jacobian"],[1,-1])
            self.assertFalse(s["warnings"])
