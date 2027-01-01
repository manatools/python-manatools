#!/usr/bin/env python3

"""Browser check of YTable cell icons on the web backend.

Boots the real server and drives a headless Firefox over Marionette (no
extra Python package; skipped with exit 0 when firefox is missing):

    python3 tests/test_table_icons_web_browser.py [screenshot.png]

Checks, in the page: theme and file icons load and sit before the label at
16x16; an icon that cannot be loaded is hidden by the JS error listener,
also in rows pushed later over the WebSocket; a checkbox cell has no icon;
a YImage loaded through the shared loader still shows; nothing violates
the CSP.

Exit code 0 = pass.
"""

import os
import sys
import tempfile
import threading
import time

# allow running from repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.dirname(__file__))
os.environ["MUI_BACKEND"] = "web"

from _png import write_png  # noqa: E402
from _marionette import Marionette, find_firefox  # noqa: E402
from manatools.aui.yui import YUI, YUI_ui  # noqa: E402
import manatools.aui.yui_common as yui  # noqa: E402

FAILURES = []

# One record per table row: the state of the first cell and its icon.
ROWS_JS = """
return Array.from(document.querySelectorAll('.mana-ytable .mana-table-inner tbody tr'))
  .filter(tr => !tr.classList.contains('mana-table-loading'))
  .map(tr => {
    const td = tr.cells[0];
    const img = td.querySelector('img.mana-table-icon');
    const rec = {label: td.textContent, imgs: tr.querySelectorAll('img').length, icon: null};
    if (img) {
      const r = img.getBoundingClientRect();
      const range = document.createRange();
      range.selectNodeContents(td);
      const text = Array.from(td.childNodes).find(n => n.nodeType === 3);
      let textLeft = null;
      if (text) { range.selectNode(text); textLeft = range.getBoundingClientRect().left; }
      rec.icon = {src: img.getAttribute('src').slice(0, 40), complete: img.complete,
                  natural: img.naturalWidth, display: getComputedStyle(img).display,
                  w: r.width, h: r.height, right: r.right, textLeft: textLeft,
                  first: td.firstChild === img};
    }
    return rec;
  });
"""

SETTLED_JS = """
const imgs = Array.from(document.querySelectorAll('img.mana-table-icon'));
return imgs.length >= arguments[0] && imgs.every(i => i.complete);
"""


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILURES.append(name)


def row(*cells):
    item = yui.YTableItem()
    for c in cells:
        if isinstance(c, tuple):
            item.addCell(c[0], c[1])
        else:
            item.addCell(c)
    return item


def main():
    if not find_firefox():
        print("firefox not found: skipped")
        return 0
    shot = sys.argv[1] if len(sys.argv) > 1 else None

    tmp = tempfile.mkdtemp(prefix="mana-table-icons-")
    png = os.path.join(tmp, "red.png")
    write_png(png)

    YUI._instance = None
    YUI._backend = None
    f = YUI_ui().widgetFactory()
    dlg = f.createMainDialog()
    vbox = f.createVBox(dlg)
    image = f.createImage(vbox, png)
    header = yui.YTableHeader()
    header.addColumn("name")
    header.addColumn("info")
    header.addColumn("", checkBox=True)
    table = f.createTable(vbox, header)
    table.addItem(row(("Theme", "folder"), "plain", True))
    table.addItem(row(("File", png), "plain", False))
    table.addItem(row(("Broken", "mana-no-such-icon-zz"), "plain", False))
    table.addItem(row("NoIcon", ("second", "folder"), False))
    cb = yui.YTableItem()
    cb.addCells("Check", "plain")
    cb.addCell(yui.YTableCell("", "folder", checked=True))
    table.addItem(cb)

    threading.Thread(target=dlg.open, daemon=True).start()
    for _ in range(50):
        if getattr(getattr(dlg, "_server", None), "port", 0):
            break
        time.sleep(0.1)
    time.sleep(0.5)
    base = f"http://127.0.0.1:{dlg._server.port}"

    ff = Marionette()
    try:
        ff.navigate(base + "/")
        # CSP violations from here on (row pushes, image loads) are recorded.
        ff.js("window.__csp = [];"
              "document.addEventListener('securitypolicyviolation',"
              " e => window.__csp.push(e.violatedDirective + ' ' + e.blockedURI));")
        ok = ff.wait_js(SETTLED_JS.replace("arguments[0]", "4"))
        check("rows pushed, icons settled", bool(ok))
        time.sleep(0.2)
        rows = {r["label"]: r for r in ff.js(ROWS_JS)}
        check("five rows", len(rows) == 5, sorted(rows))

        for label in ("Theme", "File"):
            icon = (rows.get(label) or {}).get("icon")
            if not icon:
                check(f"{label}: icon present", False, rows.get(label))
                continue
            check(f"{label}: image loaded", icon["complete"] and icon["natural"] > 0, icon)
            check(f"{label}: shown at 16x16", icon["display"] != "none"
                  and abs(icon["w"] - 16) < 0.6 and abs(icon["h"] - 16) < 0.6, icon)
            check(f"{label}: icon before label", icon["first"] and icon["textLeft"] is not None
                  and icon["right"] <= icon["textLeft"] + 0.5, icon)
        check("Theme: served by /icon/", rows["Theme"]["icon"]["src"] == "/icon/folder", rows["Theme"]["icon"])
        check("File: inlined", rows["File"]["icon"]["src"].startswith("data:image/png;base64,"), rows["File"]["icon"])

        broken = rows["Broken"]["icon"]
        check("Broken: load failed", broken and broken["natural"] == 0, broken)
        check("Broken: hidden by the error listener", broken and broken["display"] == "none"
              and broken["w"] == 0, broken)

        check("NoIcon: first cell has no icon", rows["NoIcon"]["icon"] is None and rows["NoIcon"]["imgs"] == 1,
              rows["NoIcon"])
        check("Check: checkbox cell has no icon", rows["Check"]["imgs"] == 0, rows["Check"])

        img = ff.js("const i = document.querySelector('.mana-yimage img');"
                    "return i ? {complete: i.complete, natural: i.naturalWidth,"
                    " src: i.getAttribute('src').slice(0, 22)} : null;")
        check("YImage: file shown through the shared loader", img and img["natural"] == 16
              and img["src"] == "data:image/png;base64,", img)

        if shot:
            ff.screenshot(shot)
            print(f"screenshot: {os.path.abspath(shot)}")

        # Rows replaced over the WebSocket: the listener must still catch errors.
        table.deleteAllItems()
        table.addItem(row(("Late broken", "mana-no-such-icon-yy"), "x", False))
        table.addItem(row(("Late theme", "folder"), "x", False))
        ok = ff.wait_js("const t = document.querySelector('.mana-ytable tbody');"
                        "return t && t.textContent.includes('Late theme') && "
                        "Array.from(document.querySelectorAll('img.mana-table-icon')).every(i => i.complete);")
        check("late rows pushed", bool(ok))
        time.sleep(0.2)
        rows = {r["label"]: r for r in ff.js(ROWS_JS)}
        late = (rows.get("Late broken") or {}).get("icon")
        check("late broken icon hidden", late and late["display"] == "none", late)
        late = (rows.get("Late theme") or {}).get("icon")
        check("late theme icon shown", late and late["natural"] > 0 and late["display"] != "none", late)

        csp = ff.js("return window.__csp;")
        check("no CSP violation", csp == [], csp)
    finally:
        ff.close()

    print()
    if FAILURES:
        print(f"{len(FAILURES)} check(s) failed: {', '.join(FAILURES)}")
    else:
        print("all checks passed")
    sys.stdout.flush()
    os._exit(1 if FAILURES else 0)


if __name__ == '__main__':
    main()
