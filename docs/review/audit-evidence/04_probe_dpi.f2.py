import os, sys
from PySide6.QtWidgets import QApplication, QLabel
app = QApplication([])
s = app.primaryScreen()
print("env QT_FONT_DPI=", os.environ.get("QT_FONT_DPI"), "QT_SCALE_FACTOR=", os.environ.get("QT_SCALE_FACTOR"), "QT_ENABLE_HIGHDPI_SCALING=", os.environ.get("QT_ENABLE_HIGHDPI_SCALING"))
print("screen available", s.availableGeometry(), "geometry", s.geometry(), "logicalDpi", s.logicalDotsPerInch(), "dpr", s.devicePixelRatio(), "screens", len(app.screens()))
l = QLabel("测试 Ag 12")
f = l.font()
print("app font pt", f.pointSizeF(), "px", f.pixelSize(), "fm height", l.fontMetrics().height())
