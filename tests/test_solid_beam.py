"""Analytic shapes and original MIT quality comparison fixtures."""
from contextlib import redirect_stdout
from io import StringIO
import json
from math import sqrt
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dynadiff import compare, main
from dynadiff_report import render
from dynadiff_solid_beam import beam, shape, topology

EX = Path(__file__).resolve().parents[1]/"examples"
A,B = EX/"solid-beam/base.k", EX/"solid-beam/revised.k"
CUBE = [(0,0,0),(1,0,0),(1,1,0),(0,1,0),(0,0,1),(1,0,1),(1,1,1),(0,1,1)]
NODES = "*NODE\n"+"".join(f"{i},{x},{y},{z}\n" for i,(x,y,z) in enumerate(CUBE,1))
SOLID = "*ELEMENT_SOLID\n1,7,1,2,3,4,5,6,7,8\n"
BEAM = "*ELEMENT_BEAM\n2,8,1,2,3\n"


def review(a,b,**limits):
    with TemporaryDirectory() as folder:
        paths = [Path(folder)/n for n in ("a.k","b.k")]
        for path,data in zip(paths,(a,b)):
            path.write_text("*KEYWORD\n"+data+"*END\n",encoding="utf8")
        return compare(*paths,quality=True,quality_limits=limits)["quality"]


class SolidBeamQuality(unittest.TestCase):
    def test_fixture(self):
        r = compare(A,B,quality=True,quality_limits={"min_beam_length":.5},
                    geometry=True,preview_limit=1,tol=100)
        self.assertFalse(r["changes"])
        q = json.loads(json.dumps(r["quality"],allow_nan=False))
        self.assertEqual(q["solids"]["counts"],{"new failure":2})
        self.assertEqual(q["beams"]["counts"],{"new failure":2,"resolved":1})
        self.assertEqual(q["beams"]["parts"]["22"],{"resolved":1})
        self.assertEqual(q["solids"]["candidate"]["worst"]["min_jacobian"]["eid"],101)
        row = q["solids"]["records"][0]
        self.assertAlmostEqual(row["candidate"]["values"]["min_volume"],5.5)
        self.assertEqual(row["candidate"]["values"]["min_jacobian"],-1)
        self.assertIn('id="volumePanel"',render(r,A,B,100))

    def test_cube(self):
        for scale in (.001,1,1000):
            p = [(scale*(x+11),scale*(y+15),scale*(z-10)) for x,y,z in CUBE]
            v = shape(p,"hex8")
            self.assertAlmostEqual(v["min_volume"]/scale**3,1)
            self.assertAlmostEqual(v["min_jacobian"],1)
            self.assertAlmostEqual(v["solid_aspect"],1)
            self.assertAlmostEqual(v["solid_min_edge"],scale)

    def test_inverted(self):
        rev = SOLID.replace("1,2,3,4,5,6,7,8","2,1,4,3,6,5,8,7")
        row, = review(NODES+SOLID,NODES+rev)["solids"]["records"]
        self.assertEqual(row["new_checks"],["min_jacobian","min_volume"])
        self.assertAlmostEqual(row["candidate"]["values"]["min_volume"],-1)

    def test_repeated_patterns(self):
        for ids,name,volume in [
            ([1,2,4,5,5,5,5,5],"tet4",1/6),
            ([1,2,4,4,5,6,8,8],"wedge6",.5),
            ([1,2,3,4,5,5,5,5],"pyramid5",1/3)]:
            self.assertEqual(topology(ids),name)
            values = shape([CUBE[i-1] for i in ids],name)
            self.assertAlmostEqual(values["min_volume"],volume)
            self.assertGreater(values["min_jacobian"],0)

    def test_negative_tet(self):
        v = shape([CUBE[k] for k in (0,3,1,4)],"tet4")
        self.assertAlmostEqual(v["min_volume"],-1/6)
        self.assertLess(v["min_jacobian"],0)

    def test_unsupported_and_missing(self):
        for card in (SOLID.replace("7,8","7,7"),SOLID.replace("7,8","7,99")):
            q = review(NODES+SOLID,NODES+card)["solids"]
            self.assertEqual(q["candidate"]["unassessed"],1)
            self.assertEqual(q["candidate"]["failed"],0)
            self.assertEqual(q["counts"],{"unassessed":1})
        row, = review(NODES+BEAM,NODES+BEAM.replace("2,3","2,99"))["beams"]["records"]
        self.assertEqual(row["candidate"]["error"],"missing node 99")

    def test_orientation(self):
        for p,expected in [((1,1,0),45),((-1,1,0),45),((0,0,0),0),((0,1,0),90)]:
            self.assertAlmostEqual(beam(CUBE[:2]+[p])["min_orientation"],expected)
        self.assertIsNone(beam(CUBE[:2])["min_orientation"])
        self.assertAlmostEqual(beam([CUBE[0],CUBE[6]])["min_beam_length"],sqrt(3))

    def test_zero_length(self):
        row, = review(NODES+BEAM,NODES+BEAM.replace("1,2,3","1,1,3"))["beams"]["records"]
        self.assertEqual(row["new_checks"],["min_beam_length"])
        self.assertIsNone(row["candidate"]["values"]["min_orientation"])

    def test_limit_equality(self):
        text = NODES+SOLID+BEAM
        q = review(text,text,solid_aspect=1,min_jacobian=1,min_volume=1,
                   solid_min_edge=1,min_orientation=45,min_beam_length=1)
        for key in ("solids","beams"):
            self.assertFalse(q[key]["records"])
        q = review(text,text,min_volume=1.01,min_orientation=46)
        self.assertEqual(q["beams"]["counts"],{"persistent":1})
        self.assertEqual(q["solids"]["counts"],{"persistent":1})

    def test_unsupported_limits(self):
        for name,val in (("min_jacobian",1.2),("solid_aspect",.1),("min_volume",-1),
                         ("min_beam_length",float("nan")),("min_orientation",91)):
            with self.assertRaises(ValueError):
                compare(A,B,quality_limits={name:val})

    def test_bounded(self):
        small = compare(A,B,quality_limit=1)["quality"]
        full = compare(A,B,quality_limit=0)["quality"]
        for name in ("solids","beams"):
            self.assertEqual(len(small[name]["records"]),1)
            self.assertEqual(small[name]["counts"],full[name]["counts"])
            self.assertEqual(small[name]["omitted"]+1,len(full[name]["records"]))

    def test_added_and_removed(self):
        row, = review(NODES,NODES+BEAM,min_beam_length=2)["beams"]["records"]
        self.assertEqual(row["status"],"added failing")
        row, = review(NODES+SOLID,NODES)["solids"]["records"]
        self.assertEqual(row["status"],"removed")

    def test_cli(self):
        out = StringIO()
        with redirect_stdout(out):
            self.assertEqual(main([str(A),str(B),"--strict","--min-beam-length",".5","--json"]),1)
        self.assertEqual(json.loads(out.getvalue())["quality"]["beams"]["candidate"]["failed"],2)

    def test_existing_examples(self):
        for base in EX.glob("*/base.k"):
            revised = base.with_name("revised.k")
            if revised.exists():
                with self.subTest(folder=base.parent.name):
                    json.dumps(compare(base,revised,quality=True)["quality"],allow_nan=False)
