import sys
import logging
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QTextEdit, QVBoxLayout, QWidget,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QTextCharFormat, QPen, QColor, QTextCursor, QPixmap, QPainter

from config import init_config, load_config

BG_PATH = str(Path(__file__).parent.resolve() / "background.png")
LOG_FORMAT = "%(asctime)s [%(levelname)s] %(message)s"
DATE_FORMAT = "%H:%M:%S"


class LogTextEdit(QTextEdit):
    def __init__(self, font_cfg=None, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setStyleSheet(
            "QTextEdit {"
            "  background: transparent;"
            "  border: none;"
            "  selection-background-color: rgba(100, 100, 100, 80);"
            "}"
        )

        font_cfg = font_cfg or {}
        font = QFont(font_cfg.get("family", "monospace"), font_cfg.get("size", 13))
        font.setStyleHint(QFont.Monospace)
        weight_str = font_cfg.get("weight", "Bold")
        weight = getattr(QFont, weight_str, QFont.Bold)
        font.setWeight(weight)
        self.setFont(font)

        self._fmt = QTextCharFormat()
        self._fmt.setForeground(QColor("#D0D0D0"))
        outline = QPen(QColor(0, 0, 0, 200))
        outline.setWidthF(0.4)
        self._fmt.setTextOutline(outline)

    def append_log(self, message: str):
        cursor = self.textCursor()
        cursor.movePosition(QTextCursor.End)
        cursor.setCharFormat(self._fmt)
        cursor.insertText(message + "\n")
        self.setTextCursor(cursor)
        self.ensureCursorVisible()


class LogHandler(logging.Handler):
    def __init__(self, widget: LogTextEdit):
        super().__init__()
        self.widget = widget
        self.setLevel(logging.INFO)
        self.setFormatter(logging.Formatter(LOG_FORMAT, DATE_FORMAT))

    def emit(self, record):
        self.widget.append_log(self.format(record))


class BackgroundWidget(QWidget):
    def __init__(self, image_path, parent=None):
        super().__init__(parent)
        self._pixmap = QPixmap(image_path)

    def paintEvent(self, event):
        painter = QPainter(self)
        scaled = self._pixmap.scaled(
            self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation,
        )
        x = (self.width() - scaled.width()) // 2
        y = (self.height() - scaled.height()) // 2
        painter.drawPixmap(x, y, scaled)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Android TV")
        self.resize(900, 600)

        self._cfg = init_config()

        central = BackgroundWidget(BG_PATH)
        self.setCentralWidget(central)

        layout = QVBoxLayout(central)
        layout.setContentsMargins(20, 20, 20, 20)

        self._log_widget = LogTextEdit(self._cfg.get("font"))
        layout.addWidget(self._log_widget)

        self._handler = LogHandler(self._log_widget)
        logging.getLogger().addHandler(self._handler)
        logging.getLogger().setLevel(logging.INFO)

        self._add_samples()

    def _add_samples(self):
        logging.info("Application started")


def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
