"""Qt regression coverage for SVG natural sizing inside createLeft()."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

QtWidgets = pytest.importorskip("PySide6.QtWidgets")
QtCore = pytest.importorskip("PySide6.QtCore")

from manatools.aui.yui_qt import YWidgetFactoryQt


def test_autoscaled_svg_in_create_left_keeps_intrinsic_size(tmp_path):
    svg_path = tmp_path / "banner.svg"
    svg_path.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="80" height="40" '
        'viewBox="0 0 80 40"><rect width="80" height="40" fill="#c81e1e"/>'
        "</svg>",
        encoding="utf-8",
    )

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    factory = YWidgetFactoryQt()
    alignment = factory.createLeft(None)
    image = factory.createImage(alignment, str(svg_path))
    image.setAutoScale(True)

    host = QtWidgets.QWidget()
    layout = QtWidgets.QVBoxLayout(host)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.addWidget(alignment.get_backend_widget())
    host.resize(300, 100)
    host.show()
    for _ in range(5):
        app.processEvents()

    widget = image.get_backend_widget()
    assert widget.sizeHint() == QtCore.QSize(80, 40)
    assert widget.hasHeightForWidth()
    assert widget.heightForWidth(40) == 20
    assert widget.size() == QtCore.QSize(80, 40)
    assert widget.geometry().x() == 0

    host.close()
