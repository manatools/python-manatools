#!/usr/bin/env python3

"""Headless check of YTable cell icons on the web backend.

Renders the table rows without a server and inspects the markup: theme icon
names go through /icon/<name>, file paths are inlined as data URIs, unsafe
names render no image, checkbox cells stay icon-free.

Exit code 0 = pass.
"""

import os
import sys
import tempfile

# allow running from repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.dirname(__file__))

from _png import write_png  # noqa: E402
from manatools.aui.yui_common import YTableHeader, YTableItem, YTableCell  # noqa: E402
from manatools.aui.backends.web.tableweb import YTableWeb  # noqa: E402
from manatools.aui.backends.web.commonweb import resolve_image_src  # noqa: E402

FAILURES = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILURES.append(name)


def row(*cells):
    item = YTableItem()
    for c in cells:
        if isinstance(c, tuple):
            item.addCell(c[0], c[1])
        else:
            item.addCell(c)
    return item


def main():
    tmp = tempfile.mkdtemp(prefix="mana-table-icons-")
    png = os.path.join(tmp, "red.png")
    write_png(png)

    # shared loader
    check("loader: theme name", resolve_image_src("folder") == "/icon/folder")
    check("loader: extension stripped", resolve_image_src("folder.png") == "/icon/folder")
    check("loader: file path inlined", resolve_image_src(png).startswith("data:image/png;base64,"))
    check("loader: missing file", resolve_image_src(os.path.join(tmp, "nope.png")) == "")
    check("loader: unsafe name", resolve_image_src('x" onerror="alert(1)') == "")
    # On Windows a relative path may use '/' (os.altsep): still a file path,
    # never a bare icon name.  On POSIX '/' is os.sep, so this also passes.
    rel = os.path.relpath(png)
    check("loader: relative path with slashes",
          resolve_image_src(rel.replace(os.sep, "/")).startswith("data:image/png;base64,"), rel)
    check("loader: slash path never an icon route",
          not resolve_image_src("no/such/dir/icon.png").startswith("/icon/"))
    check("loader: empty", resolve_image_src("") == "" and resolve_image_src(None) == "")

    header = YTableHeader()
    header.addColumn("name")
    header.addColumn("info")
    header.addColumn("", checkBox=True)
    table = YTableWeb(None, header)
    table.addItem(row(("Alice", "folder"), "plain", True), notify=False)
    table.addItem(row(("Bob", png), ("<b>", "user-home"), False), notify=False)
    table.addItem(row(("Eve", '"><script>'), "x", False), notify=False)
    cb = YTableCell("", "folder", checked=True)
    odd = YTableItem()
    odd.addCells("Zed", "y")
    odd.addCell(cb)
    table.addItem(odd, notify=False)

    html = table._render_rows_html()
    trs = html.split("</tr>")[:-1]
    check("four rows", len(trs) == 4, len(trs))

    check("theme icon before label",
          '<img class="mana-table-icon" src="/icon/folder" alt="" loading="lazy">Alice</td>' in trs[0], trs[0])
    check("no icon on plain cell", "<td>plain</td>" in trs[0], trs[0])
    check("file icon inlined", 'src="data:image/png;base64,' in trs[1] and ">Bob</td>" in trs[1], trs[1][:200])
    check("label still escaped", 'src="/icon/user-home" alt="" loading="lazy">&lt;b&gt;</td>' in trs[1], trs[1][-200:])
    check("unsafe icon name dropped", "<img" not in trs[2] and "<script" not in trs[2], trs[2])
    check("checkbox cell has no icon", "<img" not in trs[3], trs[3])
    check("no inline handlers", "onerror" not in html and "onload" not in html)

    # setIconName on a live cell is picked up by the next render
    table._rows[0].cell(1).setIconName("document-open")
    check("setIconName re-rendered", 'src="/icon/document-open"' in table._render_rows_html())

    if FAILURES:
        print(f"\n{len(FAILURES)} FAILED: {FAILURES}")
        return 1
    print("\nall passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
