"""Binary preview regression cases, with original synthetic geometry."""
import base64
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

from dynadiff import compare, main
from dynadiff_mesh import encode_scene
from dynadiff_report import render

ROOT = Path(__file__).resolve().parents[1] / "examples/view"
A, B = ROOT / "base.k", ROOT / "revised.k"


class MeshTests(unittest.TestCase):
    def test_limit_is_preview_only(self):
        report = compare(A, B, geometry=True, preview_limit=2)
        scene = report.pop("scene")
        self.assertEqual(report, compare(A, B))
        self.assertEqual(scene["warnings"], {"omitted": 84, "vectors omitted": 2})
        self.assertEqual(len(scene["items"]), 2)
        self.assertEqual(len(scene["vectors"]), 2)
        for bad in (0, -3, True, 1.5, "10"):
            with self.assertRaisesRegex(ValueError, "positive integer"):
                compare(A, B, geometry=True, preview_limit=bad)

    def test_shared_positions_and_moved_node(self):
        with TemporaryDirectory() as folder:
            x, y = Path(folder)/"a.k", Path(folder)/"b.k"
            deck = ("*NODE\n1,0,0,0\n2,1,0,0\n3,2,0,0\n"
                    "*ELEMENT_BEAM\n8,1,1,2\n9,1,2,3\n")
            x.write_text(deck)
            y.write_text(deck.replace("1,0,0,0", "1,0,0,0.123456789012345"))
            scene = compare(x, y, geometry=True)["scene"]
        a, b = scene["items"]
        self.assertIs(a["old"]["p"][1], b["new"]["p"][0])
        self.assertIs(a["new"]["p"][0], scene["vectors"][0]["new"])
        self.assertIsNot(a["old"]["p"][0], a["new"]["p"][0])
        _, data = encode_scene(scene)
        raw = base64.b64decode(data, validate=True)
        self.assertEqual(struct.unpack_from("<4sIIII", raw), (b"DGM1", 4, 1, 2, 1))
        nodes = list(struct.iter_unpack("<qddd", raw[20:20+4*32]))
        self.assertIn((1, 0, 0, 0.123456789012345), nodes)
        self.assertEqual(nodes.count((2, 1, 0, 0)), 1)

    def test_cli_transport(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/"view.html"
            out = io.StringIO()
            with redirect_stdout(out):
                code = main([str(A), str(B), "--html", str(path),
                             "--preview-limit", "1", "--json"])
            self.assertEqual(code, 1)
            html = path.read_text(encoding="utf8")
        self.assertNotIn("scene", json.loads(out.getvalue()))
        payload = json.loads(html.split('id="data">')[1].split('</script>')[0])
        self.assertEqual(set(payload["scene"]), {"parts", "warnings"})
        self.assertEqual(payload["scene"]["warnings"]["omitted"], 85)
        block = html.split('id="meshData">')[1].split('</script>')[0]
        self.assertEqual(struct.unpack_from("<4sIIII", base64.b64decode(block))[3:], (1, 1))

    def test_table_only(self):
        self.assertNotIn("meshData", render(compare(A, B), A, B, 0))
