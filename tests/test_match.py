"""Original MIT synthetic decks and deterministic matching checks."""
import json
from math import dist
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest

from dynadiff import compare
from dynadiff_match import spatial_matches
from dynadiff_report import render

EX = Path(__file__).resolve().parents[1]/"examples/matching"
A, B = EX/"base.k", EX/"revised.k"
NODES = "*NODE\n" + "".join(f"{n},{n},0,0\n" for n in range(1,9))
PART = "*PART\nPanel\n10,1,2\n"
PATCH = NODES + PART + "*ELEMENT_SHELL\n30,10,1,2,3,4\n"


def review(a, b, **kwargs):
    with TemporaryDirectory() as folder:
        paths = Path(folder)/"a.k", Path(folder)/"b.k"
        for path, data in zip(paths, (a,b)):
            path.write_text("*KEYWORD\n"+data+"*END\n", encoding="utf8")
        return compare(*paths, match=True, **kwargs)["match"]


def rows(report, kind):
    return [r for r in report["records"] if r["kind"] == kind]


class Matching(unittest.TestCase):
    def test_fixture_and_raw_diff(self):
        result = compare(A,B,match=True)
        json.dumps(result,allow_nan=False)
        q = result.pop("match")
        self.assertEqual(result,compare(A,B))
        self.assertEqual(q["summary"]["NODE"]["renumbered"],6)
        self.assertEqual(q["summary"]["NODE"]["ambiguous"],[2,2])
        self.assertEqual(q["summary"]["PART"]["matched"],2)
        self.assertEqual(rows(q,"PART")[0]["fields"],{"mid":[30,31]})
        self.assertEqual(rows(q,"ELEMENT_SHELL")[0]["fields"]["node order"],[[1,15,16,13],[1,13,16,15]])
        pairs = {r["baseline"]:r["candidate"] for r in rows(q,"NODE")}
        self.assertEqual((pairs[1],pairs[2]),(2,1))

    def test_independent_euclidean_tolerance(self):
        a="*NODE\n1,-0.1,0,0\n"
        b="*NODE\n2,0.2,0.4,0\n"
        self.assertEqual(review(a,b,tol=1)["summary"]["NODE"]["matched"],0)
        self.assertEqual(review(a,b,match_tol=.45)["summary"]["NODE"]["matched"],0)
        row=rows(review(a,b,match_tol=.5),"NODE")[0]
        self.assertAlmostEqual(row["distance"],.5)
        self.assertEqual(set(row["fields"]),{"x","y"})

    def test_no_greedy_reuse(self):
        a="*NODE\n1,0,0,0\n2,0.1,0,0\n"
        b="*NODE\n1,0,0,0\n"
        for x,y,counts in ((a,b,[2,1]),(b,a,[1,2])):
            info=review(x,y,match_tol=.2)["summary"]["NODE"]
            self.assertEqual(info["ambiguous"],counts)
            self.assertEqual(info["matched"],0)

    def test_spatial_search_against_all_pairs(self):
        rng=Random(16)
        for radius in (0,.25,.5,1.0):
            for _ in range(50):
                a,b=({i:tuple(rng.randint(-5,5)/4 for _ in range(3)) for i in range(20)}
                     for _ in range(2))
                pairs=[(i,j) for i,x in a.items() for j,y in b.items() if dist(x,y)<=radius]
                expected={i:j for i,j in pairs if sum(u==i for u,_ in pairs)==1
                          and sum(v==j for _,v in pairs)==1}
                self.assertEqual(spatial_matches(a,b,radius)[0],expected)

    def test_missing_and_ambiguous_nodes_block_element(self):
        for b in (PATCH+"*NODE\n9,1,0,0\n",PATCH.replace("1,2,3,4","1,2,3,99")):
            q=review(PATCH,b)
            self.assertEqual(q["summary"]["ELEMENT_SHELL"]["matched"],0)
            self.assertEqual(q["summary"]["PART"]["matched"],0)

    def test_duplicate_connectivity(self):
        q=review(PATCH,PATCH+"31,10,4,3,2,1\n")
        self.assertEqual(q["summary"]["ELEMENT_SHELL"]["ambiguous"],[1,2])
        self.assertEqual(q["summary"]["PART"]["matched"],0)

    def test_part_split_and_empty_part(self):
        a=PATCH+"31,10,2,3,5,6\n"
        b=PATCH+"31,20,2,3,5,6\n"+PART.replace("10,","20,")
        for x,y in ((a,b),(b,a),(PART,PART)):
            self.assertEqual(review(x,y)["summary"]["PART"]["matched"],0)
        self.assertEqual(review(a,b)["summary"]["ELEMENT_SHELL"]["flagged"],2)

    def test_missing_part_is_not_a_card_edit(self):
        fragment=PATCH.replace(PART,"")
        r=review(fragment,fragment)
        self.assertEqual(r["summary"]["ELEMENT_SHELL"]["edited"],0)
        self.assertEqual(r["summary"]["ELEMENT_SHELL"]["flagged"],1)

    def test_renamed_part_and_same_element_id(self):
        b=PATCH.replace("Panel","Changed").replace("10,","20,")
        q=review(PATCH,b)
        self.assertEqual(rows(q,"PART")[0]["fields"],{"title":["Panel","Changed"]})
        self.assertEqual(rows(q,"ELEMENT_SHELL")[0]["fields"],{})

    def test_triangle_and_thickness(self):
        a=NODES+PART+"*ELEMENT_SHELL_THICKNESS\n101,10,1,2,3,3\n1,1,1,1\n"
        b=a.replace("101,10,1,2,3,3","102,10,1,2,3,0").replace("1,1,1,1","1,2,1,1")
        self.assertEqual(rows(review(a,b),"ELEMENT_SHELL")[0]["fields"],{"t2":[1,2]})

    def test_beam_orientation_and_solid(self):
        a=NODES+PART+"*ELEMENT_BEAM\n20,10,1,2,3\n*ELEMENT_SOLID\n30,10,1,2,3,4,5,6,7,8\n"
        b=a.replace("20,10,1,2,3","21,10,1,2,4").replace("30,10","31,10")
        q=review(a,b)
        self.assertEqual(rows(q,"ELEMENT_BEAM")[0]["fields"],{"n3":[3,4]})
        self.assertEqual(rows(q,"ELEMENT_SOLID")[0]["fields"],{})
        self.assertEqual(q["summary"]["PART"]["matched"],1)

    def test_detail_and_preview_limits(self):
        result=compare(A,B,match_limit=1,geometry=True,preview_limit=1,integrity=True)
        q=result["match"]
        self.assertEqual(len(q["records"]),3)
        self.assertEqual(q["omitted"],11)
        self.assertEqual(q["summary"]["NODE"]["matched"],6)
        self.assertEqual(compare(A,B,match_limit=0)["match"]["omitted"],0)
        q["records"][0]["reason"]="</script><script>alert(1)"
        html=render(result,A,B,0)
        self.assertNotIn("</script><script>alert(1)",html)
        self.assertIn('id="matchPanel"',html)

    def test_bad_limits(self):
        for kwargs in (dict(match_tol=-1),dict(match_tol=float("nan")),dict(match_limit=-2)):
            with self.assertRaises(ValueError):
                compare(A,B,**kwargs)
