"""Original, deliberately minimal keyword fragments for change detection."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
import unittest

from dynadiff import catalog, compare, main, read_deck
from dynadiff_cards import INDEX, RECORDS, ROWS, RawCard, parse, resolve
from dynadiff_report import render


class Crash(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder = Path(d.name)
        self.a, self.b = self.folder/"a.k", self.folder/"b.k"

    def decks(self, old, new, partial=False):
        self.a.write_text(old, encoding="utf8")
        self.b.write_text(new, encoding="utf8")
        result = compare(self.a, self.b)
        self.assertEqual(any(result["skipped"].values()), partial, result["skipped"])
        return result["changes"]

    def test_crash_fixture(self):
        root = Path(__file__).resolve().parents[1]/"examples"/"crash"
        report = compare(root/"base.k", root/"revised.k")
        self.assertEqual(len(report["changes"]), 11)
        self.assertFalse(any(report["skipped"].values()))
        changes = {c["kind"]: c["fields"] for c in report["changes"]}
        self.assertEqual(changes["CONTACT_AUTOMATIC_SURFACE_TO_SURFACE"],
                         {"fs":[0.18,0.22], "soft":[1,2]})
        self.assertEqual(changes["MAT_ADD_DAMAGE_GISSMO"], {"ecrit":[0.21,0.23]})
        self.assertEqual(changes["CONTROL_TIMESTEP"], {"dt2ms":[-1e-6,-2e-6]})
        self.assertEqual(changes["SET_NODE_LIST"], {"members":[[3],[4]]})

    def test_known_fields(self):
        cases = [
            ("CONTROL_ENERGY","2,2,2,1","rylen"),
            ("CONTROL_BULK_VISCOSITY","1.5,0.06,1","type"),
            ("CONTROL_HOURGLASS","4,1","qh"),
            ("CONTROL_SHELL","20,1,1","irnxx"),
            ("CONTROL_CONTACT","0.1,1,1","islchk"),
            ("DATABASE_GLSTAT","1","dt"),
            ("DATABASE_EXTENT_BINARY","0,0,3,1","strflg"),
            ("DATABASE_CROSS_SECTION_SET_ID","12,rail\n30,21,1","bsid"),
            ("INITIAL_VELOCITY_NODE","3,0,0,1","vz"),
            ("INITIAL_VELOCITY_RIGID_BODY","4,1","vx"),
            ("LOAD_BODY_X","50,1","sf"),
            ("LOAD_NODE_POINT","21,3,47,1","sf"),
            ("LOAD_SEGMENT_SET","11,9,1","sf"),
            ("BOUNDARY_PRESCRIBED_MOTION_RIGID","42,3,0,8,1","sf"),
            ("CONSTRAINED_RIGID_BODIES","11,12,1","iflag"),
            ("CONSTRAINED_JOINT_REVOLUTE_ID","3,hinge\n1,2,3,4,5,6,1","rps"),
            ("CONSTRAINED_NODAL_RIGID_BODY_SPC","11,0,90,1\n1,1","con1"),
            ("ELEMENT_MASS","21,1,1","mass"),
            ("ELEMENT_DISCRETE","74,24,3,1","n2"),
            ("ELEMENT_SEATBELT_RETRACTOR","14,20,501,1","sid1"),
            ("ELEMENT_SEATBELT_PRETENSIONER","5,1,1","sbsid1"),
            ("SENSOR_DEFINE_ELEMENT","51,2,101,1,1,1,1","sf"),
            ("SECTION_SEATBELT","1,12,1","thick"),
            ("MAT_SEATBELT","14,12,1","llcid"),
            ("MAT_020","1,1,1,0.3\n1,1","con1"),
            ("MAT_057","11,1,3,1","lcid"),
            ("MAT_ADD_EROSION","21,0,1","mxpres"),
            ("MAT_126","21,0,1","e"),
            ("MAT_187","21,0,1","bulk"),
            ("MAT_258","21,0,1","e"),
            ("MAT_280","21,0,1","e"),
            ("AIRBAG_SIMPLE_AIRBAG_MODEL_ID","12,driver\n5,1,0,1","vsca"),
            ("DAMPING_PART_STIFFNESS","8,1","coef"),
            ("DEFINE_COORDINATE_NODES","33,11,12,1","n3"),
            ("DEFINE_BOX","33,0,1","xmx"),
            ("PART_INERTIA","Latch\n12,20,30\n0,0,0,1","tm"),
        ]
        for name, data, expected in cases:
            with self.subTest(keyword=name):
                old = f"*{name}\n{data}"
                c, = self.decks(old, old[:-1]+"2")
                self.assertEqual(c["fields"], {expected:[1,2]})

    def test_alias_and_exponents(self):
        self.assertFalse(self.decks("*MAT_RIGID_TITLE\nRigid\n22,7.85-9,2.1+5",
                                    "*MAT_020_TITLE\nRigid\n22,7.85D-9,210000"))
        self.assertFalse(self.decks("*MAT_1\n32,1,5", "*MAT_ELASTIC\n32,1,5"))

    def test_contact_id_reorder(self):
        one = "*CONTACT_AUTOMATIC_SINGLE_SURFACE_ID\n        12Outer skin\n20,0,2\n0.15,0.1\n1,1\n2,0.2"
        two = one.replace("12Outer", "24Inner")
        c, = self.decks(one+"\n"+two, two+"\n"+one.replace("2,0.2", "2,0.3"))
        self.assertEqual((c["id"], c["fields"]), (12, {"sofscl":[.2,.3]}))

    def test_mpp_contact(self):
        a = "*CONTACT_AUTOMATIC_SINGLE_SURFACE_ID_MPP\n54,Skin\n0,10\n3,4\n.12,.1"
        c, = self.decks(a, a.replace(".12,", ".15,"))
        self.assertEqual(c["fields"], {"fs":[.12,.15]})

    def test_fixed_sets(self):
        for name in ("SET_NODE_LIST", "SET_PART_LIST", "SET_SOLID", "SET_BEAM",
                     "SET_SHELL_LIST", "SET_DISCRETE", "DATABASE_HISTORY_NODE"):
            with self.subTest(name=name):
                h = f"*{name}\n" + ("" if name.startswith("DATABASE") else "22\n")
                a = h + "".join(f"{i:10}" for i in [2,4,5,6])
                self.assertFalse(self.decks(a, h+"6,4,2\n5,0,0"))
                c, = self.decks(a, h+"6,4,7\n5")
                self.assertEqual(c["fields"], {"members":[[2],[7]]})

    def test_ranges(self):
        a = "*SET_NODE_LIST_GENERATE_INCREMENT\n51\n1,90000000,1"
        c, = self.decks(a, a[:-1]+"2")
        self.assertEqual(c["fields"]["ranges"][1], [(1,90000000,2)])

    def test_segments(self):
        a = "*SET_SEGMENT\n10\n1,2,3,4\n7,8,9,9"
        self.assertFalse(self.decks(a, "*SET_SEGMENT\n10\n7,8,9,9\n1,2,3,4"))
        c, = self.decks(a, a.replace("1,2,3,4","4,3,2,1"))
        self.assertIn("segments", c["fields"])

    def test_parameters(self):
        a = "*PARAMETER\nRthk,1.2,Iid,90"
        c, = self.decks(a, "*PARAMETER\nIid,90,Rthk,1.3")
        self.assertEqual(c["id"], "Rthk")
        self.assertEqual(c["fields"], {"value":["1.2","1.3"]})

    def test_repeated_entities(self):
        a = "*BOUNDARY_SPC_NODE\n12,0,1\n14,0,0\n12,0,0,1"
        b = "*BOUNDARY_SPC_NODE\n14,0,0\n12,0,1\n12,0,0,0"
        c, = self.decks(a, b)
        self.assertEqual(c["id"], "12 (repeat 2)")
        self.assertEqual(c["fields"], {"dofy":[1,0]})

    def test_integration_points(self):
        a = "*INITIAL_STRESS_SHELL\n21,1,2\n-1,3,2,0,0,0,0,.02\n1,5,5,0,0,0,0,.03"
        c, = self.decks(a, a[:-1]+"4")
        self.assertEqual(c["fields"], {"ip[2].eps":[.03,.04]})
        self.assertEqual(c["id"], 21)
        self.decks(a, a.replace("21,1,2","21,1,2,7"), partial=True)

    def test_include_path(self):
        (self.folder/"sub").mkdir()
        (self.folder/"sub"/"mesh.k").write_text("*NODE\n3,1,0,0")
        a = "*INCLUDE_PATH\nsub\n*INCLUDE\nmesh.k"
        self.assertFalse(self.decks(a, "*NODE\n3,1,0,0"))
        self.assertEqual(compare(self.a,self.b)["audit"]["baseline"]["includes"][1],
                         dict(path="sub/mesh.k", depth=1))
        with self.assertRaises(ValueError):
            self.decks("*INCLUDE_PATH\n..", a)

    def test_text_only(self):
        a = "*FUTURE_CARD\n1,old"
        c, = self.decks(a, a.replace("old", "new"), partial=True)
        self.assertEqual(c["fields"]["line[1]"], ["1,old","1,new"])
        b = "*CONTROL_TIMESTEP\n1,1,1,1,1,1,1,1,1"
        self.decks(b,b,partial=True)
        with redirect_stderr(StringIO()), redirect_stdout(StringIO()):
            self.assertEqual(main([str(self.a), str(self.b), "--strict"]), 2)

    def test_multi_point_table(self):
        a = "*DEFINE_TABLE\n90\n0,31\n1,32\n2,33"
        c, = self.decks(a,a[:-2]+"34")
        self.assertEqual(c["id"], 90)
        self.assertIn([33,34], c["fields"].values())

    def test_packed_mesh(self):
        a = "*NODE\n12,1,2,3\n*ELEMENT_SHELL\n15,1,2,3,4,5"
        self.a.write_text(a)
        self.assertEqual(read_deck(self.a)[0][("NODE",12)][0]["z"],3)
        c, = self.decks(a, a.replace("12,1,2,3", "12,1,2,3,0,1"))
        self.assertEqual(c["fields"], {"tc":[None,0],"rc":[None,1]})

    def test_html(self):
        self.decks("*CONTROL_ENERGY\n1","*CONTROL_ENERGY\n2")
        report = render(compare(self.a,self.b),self.a,self.b,0)
        self.assertIn("include tree",report)
        self.assertIn('"hgen": [1, 2]',report)

    def test_mpp_flag(self):
        old = "*CONTROL_TERMINATION\n.11"
        c, = self.decks(old, old+"\n*CONTROL_MPP_IO_NODUMP")
        self.assertEqual(c["fields"], {"enabled":[None,True]})

    def test_list(self):
        out = StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["--list-keywords", "contact_"]),0)
        self.assertIn("*CONTACT_AUTOMATIC_SINGLE_SURFACE ", out.getvalue())
        self.assertNotIn("*MAT_", out.getvalue())


    def test_symbolic_property(self):
        a = "*MAT_024\n30,7.85-9,210000,0.3,&yield"
        c, = self.decks(a, a.replace("&yield", "&strength"))
        self.assertEqual(c["fields"], {"sigy":["&yield","&strength"]})

    def test_triangle_and_higher_order(self):
        a = "*ELEMENT_SHELL\n1,2,3,4,5\n2,3,4,5,6,7,8,9,10,11"
        c, = self.decks(a, a[:-2]+"12")
        self.assertEqual(c["fields"], {"n8":[11,12]})
        c, = self.decks(a, a.replace("3,4,5\n", "3,4,5,5\n"))
        self.assertEqual(c["fields"], {"n4":[None,5]})

    def test_part_blank_title(self):
        a = "*PART\n\n50,100,200"
        c, = self.decks(a, a.replace("200","201"))
        self.assertEqual(c["fields"], {"mid":[200,201]})

    def test_zero_padding_and_duplicate_set_members(self):
        a = "*SET_NODE_LIST\n15\n1,2,0,0"
        c, = self.decks(a, a.replace("1,2,0,0", "2,1,1"))
        self.assertEqual(c["fields"], {"members":[[],[1]]})

    def test_control_reorder(self):
        c1 = "*CONTROL_TERMINATION\n0.1\n"
        c2 = "*CONTROL_TIMESTEP\n" + f"{0:10}{.9:10}{'':20}{'-1.0-06':>10}\n"
        self.assertFalse(self.decks(c1+c2, "*CONTROL_TIMESTEP\n0,.9,,,-1E-6\n"+c1))

    def test_unexpanded_include_transform(self):
        # Never traverse a path without interpreting its transformation.
        a = "*INCLUDE_TRANSFORM\nmissing.k\n1,2"
        c, = self.decks(a, a[:-1]+"3", partial=True)
        self.assertEqual(c["mode"], "text only")

    def test_constrained_bodies_order(self):
        a = "*CONSTRAINED_RIGID_BODIES\n10,20,1\n10,30,0"
        self.assertFalse(self.decks(a, "*CONSTRAINED_RIGID_BODIES\n10,30,0\n10,20,1"))

    def test_excess_contact_data(self):
        a = "*CONTACT_AUTOMATIC_SINGLE_SURFACE\n1,2,3,4,5,6,7,8,9"
        c, = self.decks(a,a[:-1]+"10",partial=True)
        self.assertEqual(c["mode"], "text only")

    def test_multiple_repeated_body_loads(self):
        a = "*LOAD_BODY_X\n1,0.2\n*LOAD_BODY_X\n2,0.6"
        c, = self.decks(a,a[:-1]+"7")
        self.assertEqual(c["id"], "block 2")
        self.assertEqual(c["fields"], {"sf":[.6,.7]})

    def test_solid_state(self):
        a = "*INITIAL_STRESS_SOLID\n6,1\n1,0,0,0,0,0,.3\n9,1\n1,0,0,0,0,0,.4"
        c, = self.decks(a, a[:-1]+"5")
        self.assertEqual((c["id"],c["fields"]), (9,{"ip[1].eps":[.4,.5]}))


class Index(unittest.TestCase):
    def test_record_keys(self):
        for k, names in RECORDS.items():
            self.assertTrue(set(names) <= {s[0] for s in ROWS[INDEX[k][0]]}, k)

    def test_layout_smoke(self):
        # Artificial slot probes exercise dispatch and indexing, not solver validity.
        decoded = 0
        for keyword, mode in catalog():
            if mode == "core":
                continue
            with self.subTest(keyword=keyword):
                key, layout, title, with_id, _ = resolve(keyword)
                lines = [(",".join("2" for _ in r), "probe:1") for r in layout if r]
                if with_id:
                    lines.insert(0, ("1,Header","probe:1"))
                if title:
                    lines.insert(0, ("Probe","probe:1"))
                try:
                    method, entries = parse(keyword,lines,"probe:1")
                except RawCard:
                    continue
                self.assertIn(method, {"keyed","layout"})
                self.assertTrue(entries)
                decoded += 1
        self.assertGreater(decoded, 3400)
