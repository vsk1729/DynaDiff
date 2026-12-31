"""Original synthetic MIT deck fragments for contact review."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dynadiff import compare
from dynadiff_contacts import pairs, pair_examples
from dynadiff_report import render

EX = Path(__file__).resolve().parents[1] / "examples/contacts"
PARTS = "".join(f"*PART\nP{i}\n{i},1,1\n" for i in range(1, 6))
CARD = "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID\n8,Review\n9,4,2,3\n0.2,0.1\n1,1\n"
SET = "*SET_PART_LIST\n9\n1,2,3\n"


def review(a, b):
    with TemporaryDirectory() as folder:
        paths = [Path(folder)/name for name in ("a.k", "b.k")]
        for path, data in zip(paths, (a,b)):
            path.write_text("*KEYWORD\n"+PARTS+data+"*END\n", encoding="utf8")
        return compare(*paths, contacts=True)["contacts"]


class Contacts(unittest.TestCase):
    def test_indirect_loss_and_retained_pid(self):
        paths = EX/"base.k", EX/"revised.k"
        r = compare(*paths, contacts=True)
        json.dumps(r, allow_nan=False)
        result = r.pop("contacts")
        self.assertEqual(r, compare(*paths))
        self.assertEqual(result["lost_pids"], [11])
        self.assertEqual(result["counts"], {"modified": 2, "unchanged": 1})
        by_id = {x["id"]: x for x in result["records"]}
        self.assertEqual(by_id[50]["fields"], {})
        self.assertEqual(by_id[50]["sides"]["A"], dict(domain="PID", lost=[11,12], gained=[30]))
        self.assertEqual(by_id[50]["pairs"], dict(baseline=3, candidate=2, lost=2, gained=1))
        self.assertEqual(by_id[51]["tags"], ["friction", "penalty"])
        self.assertEqual(by_id[51]["fields"]["soft"], [1,2])
        self.assertEqual(by_id[52]["pairs"]["baseline"], 3)

    def test_generated_sets_and_replacement(self):
        b = "*SET_PART_LIST_GENERATE_INCREMENT\n9\n1,5,2\n"
        r = review(SET+CARD, b+CARD)["records"][0]
        self.assertEqual(r["pairs"], dict(baseline=3, candidate=3, lost=1, gained=1))
        self.assertEqual(r["sides"]["A"]["gained"], [5])

    def test_unresolved_surface_is_not_loss(self):
        for b in ("", SET+SET, "*SET_PART_LIST_GENERATE\n9\n1,999999999\n"):
            result = review(SET+CARD, b+CARD)
            r = result["records"][0]
            self.assertIsNone(result["lost_pids"])
            self.assertIsNone(r["sides"]["A"])
            self.assertIsNone(r["pairs"])
            self.assertNotIn("loss", r["tags"])
            self.assertEqual(r["status"], "modified")

    def test_domain_switch(self):
        r = review(SET+CARD, "*SET_NODE_LIST\n9\n1,2\n"+CARD.replace("2,3\n", "4,3\n"))["records"][0]
        self.assertIsNone(r["sides"]["A"])
        self.assertIn("domain change", r["tags"])

    def test_direct_part_to_set_and_duplicates(self):
        r = review(CARD.replace("9,4,2,3", "1,4,3,3"), SET.replace("1,2,3","1,1")+CARD)
        self.assertEqual(r["records"][0]["pairs"]["lost"], 0)
        self.assertEqual(r["lost_pids"], [])

    def test_added_removed(self):
        for a,b,tag in [(SET+CARD, SET, "loss"), (SET, SET+CARD, "gain")]:
            r = review(a,b)["records"][0]
            self.assertIn(tag, r["tags"])
            self.assertEqual(r["pairs"]["lost" if a.endswith(CARD) else "gained"], 3)

    def test_undefined_part(self):
        r = review(SET+CARD, SET.replace("1,2,3","1,2,17")+CARD)["records"][0]
        self.assertEqual(r["candidate"]["sides"]["A"]["examples"], [17])
        self.assertIn("review", r["tags"])

    def test_segment_orientation_and_shell_membership(self):
        a = "*SET_SEGMENT\n9\n1,2,3,3\n*SET_SHELL_LIST\n4\n11,12\n"+CARD.replace("9,4,2,3","9,4,0,1")
        b = a.replace("1,2,3,3", "3,2,1,0").replace("11,12","12,13")
        r = review(a,b)["records"][0]
        self.assertEqual(r["sides"]["A"]["lost"], [(1,2,3)])
        self.assertEqual(r["sides"]["B"]["gained"], [13])
        self.assertIsNone(r["pairs"])

    def test_anonymous_and_implicit(self):
        a = CARD.replace("_ID\n8,Review", "").replace("9,4,2,3", "0,4,2,3")
        r = review(a,a)["records"][0]
        self.assertIn("Matched by occurrence", r["baseline"]["issues"])
        self.assertIsNone(r["pairs"])
        self.assertEqual(r["status"], "unchanged")

    def test_counts_and_overlap(self):
        for a in (set(), {1,2}, {1,2,3,4}):
            for b in (set(), {1,2}, {2,3,5}):
                self.assertEqual(pairs(a,b), len({(x,y) for x in a for y in b if x != y}))
            self.assertEqual(pairs(a), len({(x,y) for x in a for y in a if x < y}))

    def test_examples_with_two_changed_sides(self):
        before = [{1,2,3}, {2,3,4}]
        after = [{2,3,4}, {1,2,3}]
        def explicit(s):
            return {(a,b) for a in s[0] for b in s[1] if a != b}
        self.assertEqual(set(map(tuple, pair_examples(before, after))), explicit(before)-explicit(after))
        self.assertEqual(pair_examples([{1,2,3}], [{1,2}]), [[1,3],[2,3]])
        self.assertEqual(len(pair_examples([set(range(10000))], [set()])), 10)

    def test_combined_report(self):
        a,b = EX/"base.k", EX/"revised.k"
        result = compare(a,b,contacts=True,geometry=True,impact=True,welds=True)
        result["contacts"]["records"][0]["candidate"]["heading"] = "</script><script>alert(1)"
        html = render(result,a,b,0)
        self.assertNotIn("</script><script>alert(1)", html)
        for key in ("contactPanel", "weldPanel", "impactRoot"):
            self.assertIn(f'id="{key}"', html)
