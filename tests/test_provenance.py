"""Catch unreviewed deck additions and changes in the source tree."""
import hashlib
from pathlib import Path
import unittest


class DeckInventory(unittest.TestCase):
    def test_inventory(self):
        root = Path(__file__).resolve().parents[1]
        manifest = (root / "examples/SHA256SUMS").read_text(encoding="utf8")
        registered = {}
        for entry in manifest.splitlines():
            digest, path = entry.split("  ", 1)
            self.assertNotIn(path, registered)
            registered[path] = digest
        actual = {}
        for path in root.rglob("*"):
            rel = path.relative_to(root)
            if any(d in {".venv", ".git", "build", "dist"} for d in rel.parts):
                continue
            if path.suffix.lower() in {".k", ".key", ".dyn", ".inc"} and path.is_file():
                data = path.read_bytes().replace(b"\r\n", b"\n")
                actual[rel.as_posix()] = hashlib.sha256(data).hexdigest()
        self.assertEqual(registered, actual, "Review the deck provenance in examples/README.md")
