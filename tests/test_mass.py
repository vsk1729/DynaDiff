"""Independent analytical checks using original synthetic comparison fragments."""
from contextlib import redirect_stdout
import io
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dynadiff import compare, main

EX = Path(__file__).resolve().parents[1] / "examples"
RAIL = [EX/"impact"/name for name in ("base.k", "revised.k")]

PART = """*PART
Test
10,20,30
*MAT_001
30,2,10,0.3
"""
PLATE = PART + """*NODE
1,0,0,0
2,4,0,0
3,4,3,0
4,0,3,0
*SECTION_SHELL
20,2
0.5
*ELEMENT_SHELL
11,10,1,2,3,4
"""
BRICK = PART + """*NODE
1,0,0,0
2,4,0,0
3,4,3,0
4,0,3,0
5,0,0,2
6,4,0,2
7,4,3,2
8,0,3,2
*SECTION_SOLID
20,1
*ELEMENT_SOLID
21,10,1,2,3,4,5,6,7,8
"""
LINE = PART + """*NODE
1,0,0,0
2,6,0,0
*SECTION_BEAM
20,3
0.5
*ELEMENT_BEAM
1,10,1,2
"""
POINT = """*NODE
1,0,0,0
2,2,2,0
*ELEMENT_MASS
1,1,1
2,2,1
"""


def measure(a, b=None, units="kg-m"):
    with TemporaryDirectory() as folder:
        x, y = Path(folder)/"base.k", Path(folder)/"changed.k"
        x.write_text(a)
        y.write_text(b or a)
        return compare(x, y, mass_units=units)["mass"]


class MassTests(unittest.TestCase):
    def vector(self, actual, expected):
        self.assertEqual(len(actual), len(expected))
        for v, ref in zip(actual, expected):
            self.assertAlmostEqual(v, ref, places=9)

    def box(self, deck, height):
        result = measure(deck)
        self.assertFalse(result["partial"])
        a = result["baseline"]
        m = 4*3*height*2
        self.assertAlmostEqual(a["mass_kg"], m)
        self.vector(a["cg_mm"], [2000, 1500, 1000*height/2 if deck == BRICK else 0])
        for row, expected in zip(a["inertia_kg_m2"],
                                 [[m*(9+height**2)/12, 0, 0],
                                  [0, m*(16+height**2)/12, 0], [0, 0, m*25/12]]):
            self.vector(row, expected)
        self.assertEqual(result["delta"]["mass_kg"], 0)

    def test_shell_finite_thickness(self):
        self.box(PLATE, .5)

    def test_hex_solid(self):
        self.box(BRICK, 2)

    def test_tetra(self):
        a = measure(BRICK.replace("1,2,3,4,5,6,7,8", "1,2,4,5,5,5,5,5"))["baseline"]
        self.assertAlmostEqual(a["mass_kg"], 8)
        self.vector(a["cg_mm"], [1000, 750, 500])
        self.assertAlmostEqual(a["inertia_kg_m2"][0][1], 8*4*3/80)

    def test_triangle(self):
        a = measure(PLATE.replace("1,2,3,4", "1,2,3,3"))["baseline"]
        self.assertAlmostEqual(a["mass_kg"], 6)
        self.vector(a["cg_mm"], [8000/3, 1000, 0])

    def test_tapered_shell_override(self):
        t = PLATE.replace("*ELEMENT_SHELL", "*ELEMENT_SHELL_THICKNESS") + "1,3,3,1\n"
        m = measure(PLATE, t)
        self.assertAlmostEqual(m["candidate"]["mass_kg"], 48)
        self.vector(m["candidate"]["cg_mm"], [7000/3, 1500, 0])
        self.assertAlmostEqual(m["delta"]["mass_percent"], 300)

    def test_offset_and_marea(self):
        a = measure(PLATE.replace("\n0.5\n", "\n0.5,0.5,0.5,0.5,1,2\n"))["baseline"]
        self.assertAlmostEqual(a["mass_kg"], 36)
        self.assertAlmostEqual(a["added_kg"], 24)
        self.assertAlmostEqual(a["materials_kg"]["30"], 12)
        self.assertAlmostEqual(a["cg_mm"][2], -250)

    def test_line_and_tube(self):
        a = measure(LINE)["baseline"]
        self.assertAlmostEqual(a["mass_kg"], 6)
        self.vector(a["inertia_kg_m2"][1], [0, 18, 0])
        tube = LINE.replace("20,3\n0.5", "20,1,0,0,1,0,2\n2,2,1,1")
        b = measure(tube)["baseline"]
        self.assertAlmostEqual(b["mass_kg"], 9*math.pi+12)
        self.assertAlmostEqual(b["added_kg"], 12)

    def test_signed_products_and_translation(self):
        shifted = POINT.replace("1,0,0,0", "1,10000000,0,0").replace("2,2,2,0", "2,10000002,2,0")
        result = measure(POINT, shifted)
        a = result["baseline"]
        self.vector(a["inertia_kg_m2"][0], [2, -2, 0])
        self.vector(a["inertia_kg_m2"][1], [-2, 2, 0])
        self.vector(a["inertia_kg_m2"][2], [0, 0, 4])
        self.vector(result["delta"]["cg_mm"], [1e10, 0, 0])
        self.assertEqual(result["delta"]["inertia_kg_m2"], [[0]*3]*3)

    def test_point_mass_added_and_removed(self):
        result = measure(PLATE, PLATE+"*ELEMENT_MASS\n100,1,4,99\n")
        self.assertAlmostEqual(result["delta"]["parts"]["99"]["mass_kg"], 4)
        self.assertIsNone(result["delta"]["parts"]["99"]["cg_mm"])
        self.vector(result["candidate"]["cg_mm"], [1500, 1125, 0])
        self.assertAlmostEqual(result["candidate"]["inertia_kg_m2"][2][2], 25+3*(4+2.25))
        rev = measure(PLATE+"*ELEMENT_MASS\n100,1,4,99\n", PLATE)
        self.assertAlmostEqual(rev["delta"]["mass_kg"], -4)

    def test_unit_scale_and_unknown_units(self):
        m = measure(POINT, units="tonne-mm")["baseline"]
        self.assertEqual(m["mass_kg"], 2000)
        self.vector(m["cg_mm"], [1, 1, 0])
        self.assertAlmostEqual(m["inertia_kg_m2"][2][2], .004)
        with self.assertRaises(ValueError):
            measure(POINT, units="automatic")

    def test_unknown_geometry_is_never_zero_mass(self):
        for deck in (PLATE.replace("10,20,30", "10,20,77"),
                     PLATE.replace("1,2,3,4", "1,2,3,8"),
                     BRICK.replace("1,2,3,4,5,6,7,8", "4,3,2,1,8,7,6,5"),
                     LINE.replace("20,3", "20,6")):
            m = measure(deck, PLATE)
            self.assertTrue(m["partial"])
            self.assertTrue(m["baseline"]["issues"])
            self.assertIsNone(m["baseline"]["mass_kg"])
            self.assertIsNone(m["delta"]["mass_kg"])

    def test_ambiguous_material(self):
        m = measure(PLATE+"*MAT_001\n30,3,10,0.3\n")
        self.assertTrue(m["partial"])
        self.assertIsNone(m["baseline"]["mass_kg"])

    def test_partial_coverage(self):
        m = measure(PLATE+"*ELEMENT_MASS_PART\n10,3\n*UNKNOWN_RECORD\n4\n")
        self.assertTrue(m["partial"])
        self.assertEqual(m["baseline"]["fallback_blocks"], 1)
        self.assertAlmostEqual(m["baseline"]["mass_kg"], 12)

    def test_rail_independent_mass_and_cg(self):
        result = compare(*RAIL, mass_units="tonne-mm", preview_limit=1, geometry=True, impact=True)
        m = result["mass"]
        self.assertFalse(m["partial"])
        # Two 22 mm bays. Developed width is the sum of seven straight panel lengths.
        width = 2*(21 + math.hypot(7, 36) + math.hypot(6, 6)) + 42
        dm = 44*width*.6*7.85e-6
        self.assertAlmostEqual(m["delta"]["mass_kg"], dm, places=11)
        self.assertAlmostEqual(m["delta"]["parts"]["11"]["mass_kg"], dm)
        base = m["baseline"]
        dx = dm*(198-base["cg_mm"][0])/(base["mass_kg"]+dm)
        self.assertAlmostEqual(m["delta"]["cg_mm"][0], dx)
        self.assertEqual(base["included"], {"ELEMENT_SHELL": 85})
        self.assertEqual(len(result["scene"]["items"]), 1)

    def test_cli_opt_in(self):
        self.assertNotIn("mass", compare(*RAIL))
        out = io.StringIO()
        with redirect_stdout(out):
            code = main([str(p) for p in RAIL]+["--json", "--mass-units", "tonne-mm"])
        self.assertEqual(code, 1)
        self.assertIn("mass", json.loads(out.getvalue()))
