"""Exercise the report's actual JavaScript sampler when Node is available."""
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from dynadiff_view import SCRIPT


class RenderingTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Optional Node.js check")
    def test_navigation_sample(self):
        start = SCRIPT.index("function prepareDetail(")
        end = SCRIPT.index("try{gpu=makeRenderer", start)
        test = r"""
const assert=require('assert').strict;
function run(count,budget,every){
  const mesh=Array.from({length:count},(_,i)=>({id:i,e:{flags:[i%every?'context':'modified']}}));
  const original=mesh.slice();
  const n=prepareDetail(mesh,budget);
  assert.equal(new Set(mesh).size,count);
  const kept=new Set(mesh.slice(0,n));
  for(const f of original)if(f.id%every===0)assert(kept.has(f));
  prepareDetail(original,budget);
  assert.deepEqual(mesh,original);
  return n;
}
assert.equal(run(30000,6000,100),30000);
assert.equal(run(40000,6000,100),6400);
assert.equal(run(40000,12000,100),12400);
assert.equal(run(40000,6000,1),40000);
"""
        subprocess.run(["node", "-e", SCRIPT[start:end] + test], check=True)

    def test_instrumented_grid(self):
        tool = Path(__file__).resolve().parents[1]/"tools/render_benchmark.py"
        with TemporaryDirectory() as folder:
            path = Path(folder)/"benchmark.html"
            subprocess.run([sys.executable, str(tool), str(path), "--side", "175"],
                           check=True, capture_output=True)
            html = path.read_text(encoding="utf8")
            self.assertIn("full===30276", html)
            self.assertIn("navigation_fps", html)
            self.assertIn('id="meshData"', html)
