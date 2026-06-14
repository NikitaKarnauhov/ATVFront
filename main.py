import sys
import argparse
import logging
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QListWidget, QListWidgetItem,
    QVBoxLayout, QWidget,
)
from PySide6.QtCore import Qt, QTimer, QEvent
from PySide6.QtGui import QFont, QColor, QPixmap, QPainter, QBrush

from config import init_config, load_config, save_config
from discovery import discover_hosts
from host_selector import HostSelector
from adb_client import AdbClient
from gamepad import GamepadPoller

BG_PATH = str(Path(__file__).parent.resolve() / "background.png")
LOG_FORMAT = "%(asctime)s [%(levelname)s] %(message)s"
DATE_FORMAT = "%H:%M:%S"


class LogListWidget(QListWidget):
    def __init__(self, font_cfg=None, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.NoFocus)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setStyleSheet(
            "QListWidget {"
            "  background: transparent;"
            "  border: none;"
            "}"
            "QListWidget::item {"
            "  background: transparent;"
            "  border: none;"
            "}"
        )

        font_cfg = font_cfg or {}
        family = font_cfg.get("family", "Noto Sans Mono")
        font = QFont(family, font_cfg.get("size", 13))
        font.setStyleHint(QFont.Monospace)
        weight_str = font_cfg.get("weight", "Bold")
        weight = getattr(QFont, weight_str, QFont.Bold)
        font.setWeight(weight)
        self.setFont(font)
        self._item_brush = QBrush(QColor("#D0D0D0"))

        self._max_items = 5000

    def append_log(self, message: str):
        try:
            item = QListWidgetItem(message)
            item.setForeground(self._item_brush)
            self.addItem(item)
            while self.count() > self._max_items:
                self.takeItem(0)
            self.scrollToBottom()
        except RuntimeError:
            pass


class LogHandler(logging.Handler):
    def __init__(self, widget: LogListWidget):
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


_QT_TO_ADB_KEY = {
    Qt.Key_Up: "KEY_UP",
    Qt.Key_Down: "KEY_DOWN",
    Qt.Key_Left: "KEY_LEFT",
    Qt.Key_Right: "KEY_RIGHT",
    Qt.Key_Return: "KEY_DPAD_CENTER",
    Qt.Key_Enter: "KEY_DPAD_CENTER",
    Qt.Key_Space: "KEY_DPAD_CENTER",
    Qt.Key_Backspace: "KEY_BACK",
    Qt.Key_Escape: "KEY_BACK",
    Qt.Key_Home: "KEY_HOME",
    Qt.Key_Menu: "KEY_MENU",
    Qt.Key_PageUp: "KEY_PAGE_UP",
    Qt.Key_PageDown: "KEY_PAGE_DOWN",
    Qt.Key.Key_VolumeUp: "KEY_VOLUME_UP",
    Qt.Key.Key_VolumeDown: "KEY_VOLUME_DOWN",
    Qt.Key.Key_VolumeMute: "KEY_VOLUME_MUTE",
    Qt.Key.Key_MediaPlay: "KEY_MEDIA_PLAY",
    Qt.Key.Key_MediaPause: "KEY_MEDIA_PAUSE",
    Qt.Key.Key_MediaTogglePlayPause: "KEY_MEDIA_PLAY_PAUSE",
    Qt.Key.Key_MediaStop: "KEY_MEDIA_STOP",
    Qt.Key.Key_MediaNext: "KEY_MEDIA_NEXT",
    Qt.Key.Key_MediaPrevious: "KEY_MEDIA_PREVIOUS",
}


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Android TV")
        self.resize(900, 600)

        self._cfg = init_config()
        self._selector = None
        self._darken = None
        self._adb = None
        self._gamepad = None

        central = BackgroundWidget(BG_PATH)
        self.setCentralWidget(central)

        layout = QVBoxLayout(central)
        layout.setContentsMargins(20, 20, 20, 20)

        self._log_widget = LogListWidget(self._cfg.get("font"))
        layout.addWidget(self._log_widget)

        self._handler = LogHandler(self._log_widget)
        logging.getLogger().addHandler(self._handler)
        logging.getLogger().setLevel(logging.INFO)

        stderr_handler = logging.StreamHandler()
        stderr_handler.setLevel(logging.INFO)
        stderr_handler.setFormatter(logging.Formatter(LOG_FORMAT, DATE_FORMAT))
        logging.getLogger().addHandler(stderr_handler)

        self._add_samples()

        QApplication.instance().installEventFilter(self)
        QTimer.singleShot(100, self._check_host)

    def closeEvent(self, event):
        if self._gamepad:
            self._gamepad.stop()
            self._gamepad = None
        if self._adb:
            self._adb.disconnect()
            self._adb = None
        super().closeEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        rect = self.centralWidget().rect()
        if self._darken and self._darken.isVisible():
            self._darken.setGeometry(rect)
        if self._selector and self._selector.isVisible():
            self._selector.setGeometry(rect)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.KeyPress:
            if self._selector and self._selector.isVisible():
                return super().eventFilter(obj, event)
            if self._adb and self.isActiveWindow():
                self._forward_key(event)
                return True
        return super().eventFilter(obj, event)

    def changeEvent(self, event):
        if event.type() == QEvent.ActivationChange and self._gamepad:
            if self.isActiveWindow():
                self._gamepad.resume()
            else:
                self._gamepad.pause()
        super().changeEvent(event)

    def _forward_key(self, event):
        key = _QT_TO_ADB_KEY.get(event.key())
        if key:
            self._adb.send_key(key)
            return
        ch = event.text()
        if ch and ch.strip():
            self._adb.send_char(ch)

    def _check_host(self):
        host = self._cfg.get("host", "")
        if host:
            logging.info("Using saved host: %s", host)
            parts = host.split(":")
            ip = parts[0]
            port = int(parts[1]) if len(parts) > 1 else 5555
            self._try_connect(ip, port)
            return

        self._discover_and_select()

    def _discover_and_select(self):
        logging.info("Discovering devices (timeout %ss)...",
                      self._cfg.get("discovery_timeout", 5))
        hosts = discover_hosts(self._cfg.get("discovery_timeout", 5))

        for h in hosts:
            logging.info("Found %s at %s:%d", h["name"], h["address"], h["port"])

        if not hosts:
            logging.warning("No devices found on the network")
        elif len(hosts) == 1:
            self._on_host_selected(hosts[0])
        else:
            self._show_selector(hosts)

    def _try_connect(self, ip, port=5555):
        logging.info("Connecting to %s:%d...", ip, port)

        if self._adb:
            self._adb.disconnect()
        if self._gamepad:
            self._gamepad.stop()
            self._gamepad = None

        self._adb = AdbClient(ip, port)
        if self._adb.connect():
            logging.info("Connected")
            self._cfg["host"] = f"{ip}:{port}"
            save_config(self._cfg)
            self._gamepad = GamepadPoller(self._adb.send_key_code)
            self._gamepad.start()
        else:
            logging.warning("Connection failed")
            self._adb = None
            self._cfg["host"] = ""
            save_config(self._cfg)
            self._discover_and_select()

    def _show_selector(self, hosts):
        self._show_darken()

        base_size = self._cfg.get("font", {}).get("size", 13)
        self._selector = HostSelector(hosts, base_size, None, self.centralWidget())
        self._selector.selected.connect(self._on_host_selected)
        self._selector.setGeometry(self.centralWidget().rect())
        self._selector.show()
        self._selector.raise_()

    def _on_host_selected(self, host_info):
        self._hide_darken()
        if self._selector:
            self._selector.hide()
            self._selector.deleteLater()
            self._selector = None
        logging.info("Selected %s (%s:%d)",
                      host_info["name"], host_info["address"], host_info["port"])
        self._try_connect(host_info["address"], host_info["port"])

    def _show_darken(self):
        central = self.centralWidget()
        rect = central.rect()
        self._darken = QWidget(central)
        self._darken.setStyleSheet("background: rgba(0, 0, 0, 160);")
        self._darken.setGeometry(rect)
        self._darken.show()
        self._darken.raise_()

    def _hide_darken(self):
        if self._darken:
            self._darken.hide()
            self._darken.deleteLater()
            self._darken = None

    def _add_samples(self):
        logging.info("Application started")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pair", action="store_true",
                        help="Not used with ADB mode")
    args = parser.parse_args()

    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
