"""Optional browser smoke test. Uses only synthetic DynaDiff data."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dynadiff import compare
from dynadiff_report import render


CHECKS = """
function check(condition, message) {if(!condition) throw Error(message)}
const get=id=>document.getElementById(id);
function set(id,value){
  get(id).value=value;
  get(id).dispatchEvent(new Event('input'));
}
check(get('count').textContent.includes('2 of 2'), 'initial count');
get('coverage').open=true;
check(get('audit').textContent.includes('weld-links.k'),'include tree');
get('coverage').open=false;
set('area','Connections');
check(get('rows').children.length===3,'engineering area');
set('kind','SPOTWELD_SOLID');
check(get('rows').textContent.includes('#220')&&!get('rows').textContent.includes('#210'),'filter');
set('query','missing');
check(get('rows').children.length===0,'empty search');
get('clear').click();
check(get('rows').children.length===3,'reset');
set('query','210');
check(get('rows').children.length===2,'search');
get('clear').click();
check(document.documentElement.scrollWidth<=window.innerWidth,'overflow');
document.title='DynaDiff checks passed';
"""


def fixture():
    folder = Path(__file__).resolve().parents[1] / "examples"
    a, b = folder/"weld-a.k", folder/"weld-b.k"
    report = render(compare(a, b), a, b, 0)
    return report.replace("</html>", "<script>" + CHECKS + "</script></html>")


if __name__ == "__main__":
    from playwright.sync_api import sync_playwright
    with tempfile.TemporaryDirectory() as temp, sync_playwright() as engine:
        file = Path(temp)/"test.html"
        file.write_text(fixture(), encoding="utf8")
        browser = engine.chromium.launch()
        for width in (390, 1100):
            page = browser.new_page(viewport={"width": width, "height": 780})
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(file.as_uri())
            if errors or page.title() != "DynaDiff checks passed":
                raise AssertionError((width, errors, page.title()))
            page.close()
        browser.close()
