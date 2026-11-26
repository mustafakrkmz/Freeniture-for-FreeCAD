"""A notice laid over a tab of the outputs while the project has nothing for it ("no cabinet yet").

The tab's own page stays as it is (other code finds and selects it as before); the cover sits on top of it, as large
as the page, and hides its contents until the project has what the tab shows.
"""
from typing import Any

from mobilya.ui.qt import QEvent, QLabel, Qt, QWidget


class EmptyCover(QLabel):
    def __init__(self, page: QWidget, text: str) -> None:
        super().__init__(text, page)
        self.page = page
        self.setObjectName("emptyCover")
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setAutoFillBackground(True)
        self.setStyleSheet("QLabel#emptyCover { background: palette(window); font-size: 11pt; padding: 24px; }")
        page.installEventFilter(self)
        self.hide()

    def eventFilter(self, watched: Any, event: Any) -> bool:  # noqa: N802 - Qt API
        if watched is self.page and event.type() == QEvent.Type.Resize:
            self.setGeometry(self.page.rect())
        return False

    def set_empty(self, empty: bool) -> None:
        if empty:
            self.setGeometry(self.page.rect())
            self.raise_()
        self.setVisible(empty)
