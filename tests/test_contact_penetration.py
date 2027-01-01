"""Original MIT synthetic interfaces and analytic gaps."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dynadiff import compare
from dynadiff_report import render

EX = Path(__file__).resolve().parents[1]/"examples"/"contact-penetration"
A,B = EX/"base.k",EX/"revised.k"
MESH = """*KEYWORD
*SECTION_SHELL
1,2
1,1,1,1
*PART
Base
10,1,1
*PART
Flange
20,1,1
*NODE
1,0,0,0
2,2,0,0
3,0,2,0
4,0,0,0.75
5,2,0,0.75
6,0,2,0.75
*ELEMENT_SHELL
101,10,1,2,3,3
102,20,4,5,6,6
"""
SETS = "*SET_PART_LIST\n70\n10\n*SET_SHELL_LIST\n71\n102\n"


def card(sides="10,20,3,3",width="1,1",soft=2,cid=50,single=False):
    family = "SINGLE_SURFACE" if single else "SURFACE_TO_SURFACE"
    return f"*CONTACT_AUTOMATIC_{family}_ID\n{cid},Test\n{sides}\n0.1,0\n{width}\n{soft}\n"


def review(a,b=None,mesh=MESH,**kw):
    with TemporaryDirectory() as tmp:
        old,new = Path(tmp)/"a.k",Path(tmp)/"b.k"
        for path,data in ((old,a),(new,a if b is None else b)):
            path.write_text(mesh+data+"*END\n",encoding="utf8")
        return compare(old,new,contact_penetration=True,**kw)["contact_penetration"]


class ContactPenetration(unittest.TestCase):
    def test_demo(self):
        plain = compare(A,B,penetration=True)
        self.assertNotIn("contact_penetration",plain)
        combined = compare(A,B,penetration=True,contact_penetration=True,geometry=True,contacts=True)
        self.assertEqual(plain["penetration"],combined["penetration"])
        self.assertEqual(plain["changes"],combined["changes"])
        r = combined["contact_penetration"]
        self.assertEqual(r["counts"],{"new":1,"worsened":1,"left scope":2,"entered scope":1})
        self.assertEqual(r["candidate"]["interfaces"][0]["excluded"],1)
        self.assertAlmostEqual(r["records"][0]["candidate"]["deficit"],.1)
        html = render(combined,A,B,0)
        for ident in ("cpRows","penRows"):
            self.assertEqual(html.count(f'id="{ident}"'),1)

    def test_broad_phase_expands(self):
        mesh = MESH.replace("0.75","1.4")
        r = review(card(),card(width="1,1,2,1"),mesh)
        self.assertEqual(r["counts"],{"new":1})
        self.assertAlmostEqual(r["records"][0]["candidate"]["required"],1.5)

    def test_reverse_sides(self):
        r = review(card("20,10,3,3","1,1,2,0,0.5,1.2"))
        b = r["records"][0]["candidate"]
        self.assertEqual(b["order"],"BA")
        self.assertEqual(b["thickness"],[1.2,2])

    def test_part_overrides(self):
        mesh = MESH.replace("*PART\nBase\n10,1,1","*PART_CONTACT\nBase\n10,1,1\n0,0,0,0,3,0.1")
        r = review(card(width="1,1,2,0"),mesh=mesh)
        self.assertEqual(r["records"][0]["candidate"]["thickness"],[3,1])
        mesh = mesh.replace("3,0.1","0,1.8")
        r = review(card(width="1,1,0,0,0.5,1"),mesh=mesh)
        self.assertEqual(r["records"][0]["candidate"]["thickness"],[1.8,1])

    def test_exclusions_scoped_and_repeated(self):
        both = SETS+card()+card(cid=52)
        rule = "*CONTACT_EXCLUDE_INTERACTION\n99,50\n70,0,2,0\n70,71,2,1\n"
        r = review(both,both+rule)
        self.assertEqual(r["counts"],{"persistent":1,"left scope":1})
        self.assertEqual(r["records"][-1]["candidate"]["kind"],"excluded by CEID 99")
        self.assertEqual(r["records"][-1]["cid"],50)
        self.assertEqual(review(SETS+card(soft=1)+rule)["counts"],{"persistent":1})

    def test_two_sided_rule(self):
        prefix = SETS+card()+"*CONTACT_EXCLUDE_INTERACTION\n99,50\n"
        self.assertEqual(review(prefix+"70,71,2,1\n")["counts"],{})
        self.assertEqual(review(prefix+"71,70,1,2\n")["counts"],{"persistent":1})

    def test_single_surface_and_exemptions(self):
        a = card("0,0,5,0",single=True)
        b = SETS+card("70,0,6,0",single=True)
        r = review(a,b)
        self.assertEqual(r["counts"],{"left scope":1})
        self.assertAlmostEqual(r["records"][0]["baseline"]["required"],.8)
        c = "*CONTROL_CONTACT\n.1\n0,0,0,0,0,1\n"+a
        self.assertEqual(review(a,c)["counts"],{"worsened":1})

    def test_segment_set(self):
        c = "*SET_SEGMENT\n80\n3,2,1,1\n"+card("80,20,0,3")
        self.assertEqual(review(c)["counts"],{"persistent":1})

    def test_unsupported_inputs(self):
        for b in (card("90,20,2,3"),card("10,20,3,3,77"),card(width="1,1,-1,0")):
            r = review(card(),b)
            self.assertEqual(r["counts"],{"unassessed":1})
            self.assertTrue(r["candidate"]["interfaces"][0]["warning"])

    def test_no_contacts(self):
        self.assertTrue(review("")["candidate"]["warnings"])
        self.assertEqual(review("",card())["counts"],{"entered scope":1})

    def test_limit_and_clearance(self):
        self.assertEqual(review(card(),clearance=.5)["counts"],{})
        r = review(card()+card(cid=52),penetration_limit=1)
        self.assertEqual(r["omitted"],1)
        self.assertEqual(r["counts"],{"persistent":2})
        with self.assertRaises(ValueError):
            review(card(),clearance=-1)

    def test_duplicate_interface_id(self):
        r = review(card(),card()+card())
        self.assertEqual(r["counts"],{"unassessed":1})
        self.assertTrue(all(c.get("warning") for c in r["candidate"]["interfaces"]))

    def test_missing_section_still_checks_intersection(self):
        mesh = MESH.replace("*SECTION_SHELL\n1,2\n1,1,1,1\n","").replace("0.75","0")
        r = review(card(),mesh=mesh)
        self.assertEqual(r["candidate"]["interfaces"][0]["unknown_thickness"],2)
        self.assertEqual(r["records"][0]["candidate"]["kind"],"intersection/touch")
