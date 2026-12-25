"""Strip under the graph showing the real colour of each wavelength. Visible once calibrated."""
from PyQt5.QtCore import QPointF, QRectF
from PyQt5.QtGui import QBrush, QColor, QLinearGradient, QPainter
from PyQt5.QtWidgets import QWidget

# wavelength in nm, approximate colour on screen
COLORS = ((380, "#2a0a3a"), (410, "#6a10c8"), (440, "#2a2aff"), (490, "#00c8ff"), (510, "#00e060"),
          (550, "#8ef000"), (580, "#ffe600"), (610, "#ff8c00"), (650, "#ff1e00"), (700, "#a80000"), (750, "#2a0000"))


def wavelength_brush(opacity):
    """Fill for the area under a calibrated graph: each part gets the colour of its wavelength."""
    first, last = COLORS[0][0], COLORS[-1][0]
    gradient = QLinearGradient(QPointF(first, 0), QPointF(last, 0))
    for wavelength, name in COLORS:
        color = QColor(name)
        color.setAlpha(opacity)
        gradient.setColorAt((wavelength - first) / (last - first), color)
    return QBrush(gradient)


class SpectrumBar(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._plot = None

    def follow(self, plot):
        self._plot = plot
        plot.getViewBox().sigRangeChanged.connect(lambda *_: self.update())
        plot.getViewBox().sigResized.connect(lambda *_: self.update())

    def paintEvent(self, _event):
        if self._plot is None:
            return
        box = self._plot.getViewBox()
        area = box.sceneBoundingRect()
        (low, high), _ = box.viewRange()
        if high <= low:
            return

        def pixel(wavelength):
            return area.left() + (wavelength - low) / (high - low) * area.width()
        first, last = pixel(COLORS[0][0]), pixel(COLORS[-1][0])
        gradient = QLinearGradient(QPointF(first, 0), QPointF(last, 0))
        for wavelength, color in COLORS:
            gradient.setColorAt((wavelength - COLORS[0][0]) / (COLORS[-1][0] - COLORS[0][0]), QColor(color))
        painter = QPainter(self)
        strip = QRectF(area.left(), 0, area.width(), self.height())
        painter.fillRect(strip, QColor(127, 127, 127, 40))
        painter.setClipRect(strip)
        painter.fillRect(QRectF(first, 0, last - first, self.height()), gradient)
