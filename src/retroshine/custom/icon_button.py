from pathlib import Path
from PyQt6.QtCore import Qt, QSize, QRectF, QByteArray, QEvent
from PyQt6.QtGui import QIcon, QPixmap, QPainter, QPalette
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import QToolButton, QSizePolicy
from retroshine.utils.packaging import resource_path


class IconButton(QToolButton):
    """Icon-only button whose height equals the tallest reference widget."""

    def __init__(self, svg_name, refs, aspect=None, parent=None):
        super().__init__(parent)
        svg_name = Path(svg_name).name
        self._svg = resource_path(f"icons/{svg_name}").read_text(encoding="utf-8")  # must use currentColor
        self._refs = list(refs)
        self.aspect = aspect or 1.5  # button width : height
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setAutoRaise(False)
        self._refresh()

    def button_height(self) -> int:
        return max(r.sizeHint().height() for r in self._refs)

    def sizeHint(self) -> QSize:
        h = self.button_height()
        w = round(h * self.aspect)
        return QSize(w, h)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def _render(self, color, width: int, height: int, dpr: float) -> QPixmap:
        width, height = round(width * dpr), round(height * dpr)
        svg = self._svg.replace("currentColor", color.name())
        renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
        pm = QPixmap(width, height)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        renderer.render(p, QRectF(0, 0, width, height))
        p.end()
        return pm

    def _refresh(self):
        icon_height = round(self.button_height() * 0.667)
        icon_width = icon_height  # all icons are square
        self.setIconSize(QSize(icon_width, icon_height))
        dpr = self.devicePixelRatioF()
        icon = QIcon()
        for group, mode in ((QPalette.ColorGroup.Active, QIcon.Mode.Normal),
                            (QPalette.ColorGroup.Disabled, QIcon.Mode.Disabled)):
            color = self.palette().color(group, QPalette.ColorRole.ButtonText)
            icon.addPixmap(self._render(color, icon_width, icon_height, dpr), mode)
        self.setIcon(icon)

    def changeEvent(self, e):
        if e.type() in (QEvent.Type.PaletteChange, QEvent.Type.StyleChange,
                        QEvent.Type.FontChange):
            self.updateGeometry()
            self._refresh()
        super().changeEvent(e)