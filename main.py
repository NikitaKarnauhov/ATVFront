import sys
import logging
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QTextEdit, QVBoxLayout, QWidget,
)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QTextCharFormat, QPen, QColor, QTextCursor, QPixmap, QPainter

from config import init_config, load_config, save_config
from discovery import discover_hosts
from host_selector import HostSelector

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
        self._selector = None
        self._darken = None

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

        QTimer.singleShot(100, self._check_host)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        rect = self.centralWidget().rect()
        if self._darken and self._darken.isVisible():
            self._darken.setGeometry(rect)
        if self._selector and self._selector.isVisible():
            self._selector.setGeometry(rect)

    def _check_host(self):
        host = self._cfg.get("host", "")
        if host:
            logging.info("Using saved host: %s", host)
            return

        logging.info("Discovering devices (timeout %ss)...",
                      self._cfg.get("discovery_timeout", 5))
        hosts = discover_hosts(self._cfg.get("discovery_timeout", 5))

        for h in hosts:
            logging.info("Found %s at %s:%d", h["name"], h["address"], h["port"])

        if not hosts:
            logging.warning("No devices found on the network")
        elif len(hosts) == 1:
            self._on_host_selected(f"{hosts[0]['address']}:{hosts[0]['port']}", hosts[0])
        else:
            self._show_selector(hosts)

    def _show_selector(self, hosts):
        central = self.centralWidget()
        rect = central.rect()

        self._darken = QWidget(central)
        self._darken.setStyleSheet("background: rgba(0, 0, 0, 160);")
        self._darken.setGeometry(rect)
        self._darken.show()
        self._darken.raise_()

        base_size = self._cfg.get("font", {}).get("size", 13)
        self._selector = HostSelector(hosts, base_size, central)
        self._selector.selected.connect(self._on_host_selected)
        self._selector.setGeometry(rect)
        self._selector.show()
        self._selector.raise_()

    def _on_host_selected(self, host_key, host_info):
        if self._darken:
            self._darken.hide()
            self._darken.deleteLater()
            self._darken = None
        if self._selector:
            self._selector.hide()
            self._selector.deleteLater()
            self._selector = None
        self._cfg["host"] = host_key
        save_config(self._cfg)
        logging.info("Selected %s (%s)", host_info["name"], host_key)

    def _add_samples(self):
        logging.info("Application started")


def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
