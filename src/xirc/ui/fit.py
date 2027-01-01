"""Windows that follow their content: when "More options" opens, the dialog grows as far as the screen allows,
and what does not fit scrolls instead of being squashed."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QApplication, QDialog, QFrame, QLabel, QScrollArea, QWidget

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


class WrapLabel(QLabel):
    """A wrapped label that always keeps the height its text needs at its width. Qt's layouts only use the
    label's minimum size, which ignores wrapping: with little room (a short window, a larger system font, a
    long path in the text) the label was squashed and its last lines were cut. Here the minimum height follows
    the text and the width, so the layout shrinks something else (a list) or the window grows instead."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setWordWrap(True)

    def setText(self, text: str) -> None:
        super().setText(text)
        # before the layout has given it a width, measure at its own guess; the first resize corrects it
        self._keep_height(self.width() if self.testAttribute(Qt.WA_Resized) else self.sizeHint().width())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        # the width it really got: this first resize arrives before its window counts as visible
        self._keep_height(event.size().width())

    def _keep_height(self, width: int) -> None:
        need = self.heightForWidth(width) if self.text() and width > 0 else 0
        if need >= 0 and need != self.minimumHeight():
            self.setMinimumHeight(need)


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
