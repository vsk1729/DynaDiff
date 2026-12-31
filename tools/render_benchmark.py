"""Build an instrumented offline report from an original synthetic shell grid."""
import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dynadiff import compare
from dynadiff_report import render
from tools.benchmark import grid

PROBE = """
<script>
(async()=>{
  const canvas=document.getElementById('mesh'),ctx=canvas.getContext('2d');
  const next=()=>new Promise(resolve=>requestAnimationFrame(resolve));
  const sync=()=>ctx.getImageData(0,0,1,1);
  function check(ok,msg){if(!ok)throw Error(msg)}
  function visible(){
    const pixels=ctx.getImageData(0,0,canvas.width,canvas.height).data;
    let count=0;
    for(let i=3;i<pixels.length;i+=4)if(pixels[i])count++;
    return count;
  }
  await next();sync();
  const first=performance.now(),full=Number(canvas.dataset.faces);
  const renderer=document.getElementById('renderer').textContent;
  check(full===EXPECTED && canvas.dataset.detail==='full','initial detail');
  const pixels=visible();
  check(pixels>5000,'empty frame');
  const timings=[];
  let reduced=0;
  for(let i=0;i<22;i++){
    const start=performance.now();
    canvas.dispatchEvent(new KeyboardEvent('keydown',{key:i%2?'ArrowLeft':'ArrowRight'}));
    await next();sync();
    const elapsed=performance.now()-start;
    check(canvas.dataset.detail==='reduced','missing navigation detail');
    reduced=Number(canvas.dataset.faces);
    check(reduced===(renderer==='WebGL'?12001:6001),'unexpected navigation count');
    if(i>=2)timings.push(elapsed);
  }
  const end=performance.now();
  await new Promise(resolve=>setTimeout(resolve,250));await next();sync();
  check(Number(canvas.dataset.faces)===full && canvas.dataset.detail==='full','restore');
  check(document.getElementById('renderer').textContent===renderer,'renderer changed');
  check(visible()===pixels,'restored coverage');
  const ms=timings.reduce((a,b)=>a+b,0);
  const result={renderer,full,reduced,pixels,width:canvas.width,height:canvas.height,
    first_ms:Math.round(first),restore_ms:Math.round(performance.now()-end),
    sampled_frames:timings.length,navigation_fps:+(1000*timings.length/ms).toFixed(2)};
  document.title='PASS '+JSON.stringify(result);
  document.getElementById('hint').textContent=document.title;
})().catch(e=>{document.title='FAIL '+e.message});
</script>
"""


def instrument(html, count):
    return html.replace("</html>", PROBE.replace("EXPECTED", str(count)) + "</html>")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--side", type=int, default=1001)
    args = parser.parse_args()
    if args.side < 175 or args.output.exists():
        parser.error("Use at least 175 nodes per side and a fresh HTML output path")
    count = (args.side - 1)**2
    with TemporaryDirectory() as folder:
        a, b = (Path(folder)/name for name in ("base.k", "revision.k"))
        grid(a, args.side, False)
        grid(b, args.side, True)
        start = perf_counter()
        result = compare(a, b, geometry=True, preview_limit=count)
        scene = result["scene"]
        if len(scene["items"]) != count or scene["warnings"] or len(result["changes"]) != 2:
            raise AssertionError("Incomplete comparison or preview")
        html = instrument(render(result, a, b, 0), count)
        with args.output.open("xb") as out:
            out.write(html.encode("utf8"))
        print(f"{count:,} shells, {args.output.stat().st_size:,} bytes, {perf_counter()-start:.2f} s")
        print("Open the report in a foreground tab and wait for PASS or FAIL in its title.")


if __name__ == "__main__":
    main()
