"""Windows that follow their content: when "More options" opens, the dialog grows as far as the screen allows,
and what does not fit scrolls instead of being squashed."""
from __future__ import annotations

from PySide6.QtCore import QSize
from PySide6.QtWidgets import QApplication, QDialog, QFrame, QScrollArea, QWidget

SCREEN_MARGIN = 48          # room left for the title bar and the desktop's panels


class FitScrollArea(QScrollArea):
    """A scroll area that asks for the whole size of its content (so the dialog grows to show it) but can be
    made smaller, scrolling then."""

    def __init__(self, widget: QWidget, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setWidget(widget)

    def sizeHint(self) -> QSize:
        w = self.widget()
        if w is None:
            return super().sizeHint()
        hint = w.sizeHint()
        bar = self.verticalScrollBar().sizeHint().width()
        return QSize(hint.width() + bar, hint.height() + 2 * self.frameWidth())

    def minimumSizeHint(self) -> QSize:
        w = self.widget()
        width = w.minimumSizeHint().width() if w is not None else 200
        return QSize(width, 120)


def fit_window(widget: QWidget) -> None:
    """Resize the dialog that holds *widget* to its content, within the screen."""
    win = widget.window()
    if not isinstance(win, QDialog) or not win.isVisible() or win.isMaximized() or win.isFullScreen():
        return
    if win.layout() is not None:
        win.layout().activate()
    screen = win.screen() or QApplication.primaryScreen()
    if screen is None:
        return
    avail = screen.availableGeometry()
    hint = win.sizeHint().expandedTo(win.minimumSizeHint())
    width = max(win.width(), min(hint.width(), avail.width() - SCREEN_MARGIN))
    height = min(hint.height(), avail.height() - SCREEN_MARGIN)
    win.resize(width, max(height, win.minimumSizeHint().height() if hint.height() <= height else height))
    geo = win.frameGeometry()
    if geo.bottom() > avail.bottom():                     # keep the buttons on screen
        win.move(geo.x(), max(avail.top(), avail.bottom() - geo.height()))
