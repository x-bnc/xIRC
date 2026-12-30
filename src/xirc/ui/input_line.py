"""Single-line message input with history, tab completion, spell checking and
multi-line paste detection. Built on QPlainTextEdit so misspelled words can be
underlined; exposes a QLineEdit-like API (text, setText, insert, ...)."""
from __future__ import annotations

import re

from typing import Callable

from PySide6.QtCore import QEvent, QMimeData, Qt, Signal
from PySide6.QtGui import (QColor, QGuiApplication, QKeySequence, QSyntaxHighlighter, QTextCharFormat, QTextCursor,
                           QTextOption)
from PySide6.QtWidgets import QFrame, QMenu, QPlainTextEdit, QSizePolicy

from ..protocol import formatting
from ..spell import SpellChecker, misspelled_ranges
from ..i18n import _

HISTORY_MAX = 500


SECRET_COMMAND = re.compile(r"^/(setkey|pass|oper|identify|ns\s+(identify|register|ghost|recover|set\s+password)|"
                            r"(msg|query)\s+nickserv\s+(identify|register|ghost|recover|set\s+password))\b", re.I)

class _SpellHighlighter(QSyntaxHighlighter):
    def __init__(self, editor: "InputLine"):
        super().__init__(editor.document())
        self.editor = editor
        self.fmt = QTextCharFormat()
        self.fmt.setUnderlineStyle(QTextCharFormat.SpellCheckUnderline)
        self.fmt.setUnderlineColor(QColor("#ff5c5c"))

    def highlightBlock(self, text: str) -> None:
        sc = self.editor.spell
        if not self.editor.spell_enabled or sc is None or not sc.ready:
            return
        extra = self.editor.known_words() if self.editor.known_words else None
        for start, length in misspelled_ranges(text, sc, extra):
            self.setFormat(start, length, self.fmt)


class InputLine(QPlainTextEdit):
    submitted = Signal(str)
    multiline_paste = Signal(str)
    returnPressed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setPlaceholderText(_("Escribe un mensaje o /help…"))
        self.setAccessibleName(_("Campo de escritura"))
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setWordWrapMode(QTextOption.NoWrap)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setTabChangesFocus(False)
        self.setFrameShape(QFrame.StyledPanel)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.document().setDocumentMargin(2)
        self._fix_height()
        self.history: list[str] = []
        self._hist_pos: int | None = None
        self._draft = ""
        self.completion_source: Callable[[str, bool, bool], list[str]] | None = None
        self.completion_suffix = ": "
        self._comp: dict | None = None
        self.spell: SpellChecker | None = None
        self.spell_enabled = False
        self.known_words: Callable[[], set[str]] | None = None
        self._highlighter = _SpellHighlighter(self)
        self.returnPressed.connect(self._on_return)

    def _fix_height(self) -> None:
        fm = self.fontMetrics()
        self.setFixedHeight(fm.lineSpacing() + 2 * int(self.document().documentMargin()) + 16)

    def changeEvent(self, e) -> None:
        super().changeEvent(e)
        if e.type() in (QEvent.FontChange, QEvent.StyleChange):
            self._fix_height()

    # ----------------------------------------------------- QLineEdit-like API
    def text(self) -> str:
        return self.toPlainText()

    def setText(self, text: str) -> None:
        self.setPlainText(text.replace("\n", " "))
        self.moveCursor(QTextCursor.End)

    def insert(self, text: str) -> None:
        self.insertPlainText(text.replace("\r", "").replace("\n", " "))

    def cursorPosition(self) -> int:
        return self.textCursor().position()

    def setCursorPosition(self, pos: int) -> None:
        c = self.textCursor()
        c.setPosition(max(0, min(pos, len(self.text()))))
        self.setTextCursor(c)

    def selectAll(self) -> None:
        super().selectAll()

    def set_spell(self, checker: SpellChecker | None, enabled: bool) -> None:
        self.spell = checker
        self.spell_enabled = enabled and checker is not None
        self._highlighter.rehighlight()

    def rehighlight(self) -> None:
        self._highlighter.rehighlight()

    # ----------------------------------------------------------- submit
    def _on_return(self) -> None:
        text = self.text()
        if not text:
            return
        if not SECRET_COMMAND.match(text):          # keys and passwords never go to the history
            self.history.append(text)
        if len(self.history) > HISTORY_MAX:
            del self.history[0]
        self._hist_pos = None
        self.clear()
        self.submitted.emit(text)

    # ------------------------------------------------------------ keys
    def event(self, e):  # catch Tab before focus navigation does
        if e.type() == QEvent.KeyPress and e.key() == Qt.Key_Tab and not e.modifiers() & (Qt.ControlModifier | Qt.AltModifier):
            self._complete()
            return True
        return super().event(e)

    def keyPressEvent(self, e) -> None:
        if e.key() != Qt.Key_Tab:
            self._comp = None
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.returnPressed.emit()
            return
        if e.key() == Qt.Key_Up:
            self._history_step(-1)
            return
        if e.key() == Qt.Key_Down:
            self._history_step(1)
            return
        mods = e.modifiers()
        if mods & Qt.ControlModifier and not mods & Qt.ShiftModifier:
            codes = {Qt.Key_B: formatting.BOLD, Qt.Key_I: formatting.ITALIC, Qt.Key_U: formatting.UNDERLINE,
                     Qt.Key_K: formatting.COLOR, Qt.Key_O: formatting.RESET}
            if e.key() in codes:
                self.insertPlainText(codes[e.key()])
                return
        super().keyPressEvent(e)

    def insertFromMimeData(self, source: QMimeData) -> None:
        """Handles Ctrl+V, the context-menu paste and drag & drop."""
        if source.hasUrls() and not source.hasText():
            text = " ".join(u.toString() for u in source.urls())
        else:
            text = source.text()
        if not text:
            return
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        if "\n" in text.strip("\n"):
            current = self.text()
            if current:
                text = current + text
                self.clear()
            self.multiline_paste.emit(text.strip("\n"))
        else:
            self.insertPlainText(text.strip("\n"))

    def contextMenuEvent(self, e) -> None:
        menu: QMenu = self.createStandardContextMenu()
        cur = self.cursorForPosition(e.pos())
        cur.select(QTextCursor.WordUnderCursor)
        word = cur.selectedText()
        sc = self.spell
        if self.spell_enabled and sc and sc.ready and word and any(
                s <= cur.selectionStart() < s + l for s, l in misspelled_ranges(self.text(), sc,
                                                                              self.known_words() if self.known_words else None)):
            first = menu.actions()[0] if menu.actions() else None
            sugg = sc.suggestions(word)
            for s in sugg:
                act = menu.addAction(s)
                act.triggered.connect(lambda _u=False, c=QTextCursor(cur), rep=s: (c.insertText(rep), self.rehighlight()))
                menu.insertAction(first, act)
            if not sugg:
                none = menu.addAction(_("(sin sugerencias)"))
                none.setEnabled(False)
                menu.insertAction(first, none)
            add = menu.addAction(_('Añadir «{word}» al diccionario').format(word=word))
            add.triggered.connect(lambda: (sc.add_to_personal(word), self.rehighlight()))
            ign = menu.addAction(_("Ignorar en esta sesión"))
            ign.triggered.connect(lambda: (sc.ignore(word), self.rehighlight()))
            menu.insertAction(first, add)
            menu.insertAction(first, ign)
            menu.insertSeparator(first)
        menu.exec(e.globalPos())

    def _history_step(self, step: int) -> None:
        if not self.history:
            return
        if self._hist_pos is None:
            if step > 0:
                return
            self._draft = self.text()
            self._hist_pos = len(self.history)
        self._hist_pos += step
        if self._hist_pos >= len(self.history):
            self._hist_pos = None
            self.setText(self._draft)
            return
        self._hist_pos = max(0, self._hist_pos)
        self.setText(self.history[self._hist_pos])

    # ------------------------------------------------------- completion
    def _complete(self) -> None:
        if self.completion_source is None:
            return
        text = self.text()
        if self._comp and self._comp.get("text") == text and self._comp["cands"]:
            c = self._comp
            c["idx"] = (c["idx"] + 1) % len(c["cands"])
        else:
            pos = self.cursorPosition()
            start = text.rfind(" ", 0, pos) + 1
            word = text[start:pos]
            if not word:
                return
            at_line_start = start == 0
            is_command = at_line_start and word.startswith("/")
            cands = self.completion_source(word, at_line_start, is_command)
            if not cands:
                return
            c = self._comp = {"start": start, "end": pos, "cands": cands, "idx": 0, "before": text[:start],
                              "after": text[pos:], "at_start": at_line_start, "command": is_command}
        cand = c["cands"][c["idx"]]
        if c["command"]:
            suffix = " "
        elif c["at_start"] and not cand.startswith(("#", "&")):
            suffix = self.completion_suffix
        else:
            suffix = " "
        after = c["after"]
        if after.startswith(" "):
            suffix = suffix.rstrip(" ")
        new = c["before"] + cand + suffix + after
        self.setText(new)
        self.setCursorPosition(len(c["before"] + cand + suffix))
        c["text"] = new
