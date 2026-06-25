import sys
import argparse
import logging
from pathlib import Path

_VENDOR = str(Path(__file__).parent / "_vendor")
if _VENDOR not in sys.path:
    sys.path.insert(0, _VENDOR)

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QListWidget, QListWidgetItem,
    QVBoxLayout, QWidget,
)
from PySide6.QtCore import Qt, QTimer, QEvent
from PySide6.QtGui import QFont, QColor, QPixmap, QPainter, QBrush, QIcon

from config import init_config, load_config, save_config
from discovery import discover_hosts
from host_selector import HostSelector
from adb_client import AdbClient
from musiccast import MusicCastClient
from gamepad import GamepadPoller
from i18n import _, __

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
        self._was_large = False
        self.setWindowTitle(_("Android TV"))
        self.resize(900, 600)

        self._cfg = init_config()
        self._selector = None
        self._darken = None
        self._adb = None
        self._mcast = None
        self._gamepad = None
        self._device_type = None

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
        QTimer.singleShot(100, self._check_hosts)

    def closeEvent(self, event):
        if self._gamepad:
            self._gamepad.stop()
            self._gamepad = None
        self._adb = None
        self._mcast = None
        super().closeEvent(event)

    def changeEvent(self, event):
        if event.type() == QEvent.ActivationChange and self._gamepad:
            if self.isActiveWindow():
                self._gamepad.resume()
            else:
                self._gamepad.pause()
        super().changeEvent(event)
        self._check_input_switch()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        rect = self.centralWidget().rect()
        if self._darken and self._darken.isVisible():
            self._darken.setGeometry(rect)
        if self._selector and self._selector.isVisible():
            self._selector.setGeometry(rect)
        self._check_input_switch()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.KeyPress:
            if self._selector and self._selector.isVisible():
                return super().eventFilter(obj, event)
            if self._device_type and self.isActiveWindow():
                self._forward_key(event)
                return True
        return super().eventFilter(obj, event)

    def _forward_key(self, event):
        key = _QT_TO_ADB_KEY.get(event.key())
        if key:
            if self._device_type == "musiccast" and self._mcast:
                self._mcast.send_key(key)
            elif self._device_type == "adb" and self._adb:
                self._adb.send_key(key)
            return
        ch = event.text()
        if ch and ch.strip() and self._adb:
            self._adb.send_char(ch)

    def _check_input_switch(self):
        is_large = self.isFullScreen() or self.isMaximized()
        if is_large == self._was_large:
            return
        self._was_large = is_large
        if not self._mcast:
            return
        if is_large:
            self._mcast.set_input("hdmi2")
        else:
            self._mcast.set_input("hdmi1")

    def _check_hosts(self):
        adb_host = self._cfg.get("adb_host", "")
        mcast_host = self._cfg.get("mcast_host", "")

        if adb_host:
            logging.info(__("Using saved ADB host: %s", adb_host))
            if ":" in adb_host:
                parts = adb_host.split(":")
                self._try_adb_connect({
                    "address": parts[0],
                    "port": int(parts[1]) if len(parts) > 1 else 5555,
                })
            else:
                self._try_adb_connect({"serial": adb_host, "address": "usb", "port": 0})

        if mcast_host:
            logging.info(__("Using saved MusicCast host: %s", mcast_host))
            parts = mcast_host.split(":")
            ip = parts[0]
            port = int(parts[1]) if len(parts) > 1 else 80
            self._try_mcast_connect(ip, port)

        if adb_host or mcast_host:
            if not adb_host:
                self._discover_and_select_adb()
            return

        self._discover_all()

    def _discover_all(self):
        logging.info(
            __("Discovering devices (timeout %ss)...",
               self._cfg.get("discovery_timeout", 5))
        )
        hosts = discover_hosts(self._cfg.get("discovery_timeout", 5))

        adb_hosts = [h for h in hosts if h.get("type") in ("adb", "adb_usb")]
        mcast_hosts = [h for h in hosts if h.get("type") == "musiccast"]

        for h in hosts:
            logging.info(
                __("Found %s [%s] at %s:%d",
                   h["name"], h.get("type", ""), h["address"], h["port"])
            )

        if len(mcast_hosts) == 1:
            mc = mcast_hosts[0]
            logging.info(__("Auto-selecting MusicCast %s", mc["name"]))
            self._try_mcast_connect(mc["address"], mc["port"])
        elif len(mcast_hosts) > 1:
            logging.info(__("Multiple MusicCast devices found, please select one"))
            self._show_selector(mcast_hosts, target="musiccast")
            return

        if len(adb_hosts) == 1:
            self._on_adb_selected(adb_hosts[0])
        elif len(adb_hosts) > 1:
            self._show_selector(adb_hosts, target="adb")
        elif not adb_hosts:
            logging.warning(__("No ADB devices found"))

    def _discover_and_select_adb(self):
        logging.info(
            __("Discovering ADB devices (timeout %ss)...",
               self._cfg.get("discovery_timeout", 5))
        )
        hosts = discover_hosts(self._cfg.get("discovery_timeout", 5))
        adb_hosts = [h for h in hosts if h.get("type") in ("adb", "adb_usb")]

        for h in adb_hosts:
            logging.info(__("Found %s at %s:%d", h["name"], h["address"], h["port"]))

        if not adb_hosts:
            logging.warning(__("No ADB devices found"))
        elif len(adb_hosts) == 1:
            self._on_adb_selected(adb_hosts[0])
        else:
            self._show_selector(adb_hosts, target="adb")

    def _try_adb_connect(self, host_info, name=""):
        serial = host_info.get("serial")
        ip = host_info.get("address")
        port = host_info.get("port", 5555)

        if serial:
            logging.info(__("Connecting ADB to USB %s...", serial))
        else:
            logging.info(__("Connecting ADB to %s:%d...", ip, port))

        if self._gamepad:
            self._gamepad.stop()
            self._gamepad = None

        self._adb = AdbClient(serial=serial, host=ip, port=port)
        if self._adb.connect():
            logging.info(__("ADB connected"))
            self._device_type = "adb"
            if serial:
                self._cfg["adb_host"] = serial
            else:
                self._cfg["adb_host"] = f"{ip}:{port}"

            device_name = name or self._adb.get_device_name()
            if device_name:
                self._cfg["adb_name"] = device_name
            save_config(self._cfg)

            title = device_name or f"{ip}:{port}"
            self.setWindowTitle(f"Android TV — {title}")
            self._gamepad = GamepadPoller(self._adb.send_key_code)
            self._gamepad.start()
        else:
            logging.warning(__("ADB connection failed"))
            self._adb = None
            self._device_type = None
            self._cfg["adb_host"] = ""
            save_config(self._cfg)

    def _try_mcast_connect(self, ip, port=80):
        logging.info(__("Connecting MusicCast to %s:%d...", ip, port))
        self._mcast = MusicCastClient(ip, port)
        if self._mcast.connect():
            logging.info(__("MusicCast connected"))
            self._cfg["mcast_host"] = f"{ip}:{port}"
            save_config(self._cfg)
            self._check_input_switch()
        else:
            logging.warning(__("MusicCast connection failed"))
            self._mcast = None
            self._rediscover_mcast()

    def _rediscover_mcast(self):
        from musiccast import discover_musiccast
        hosts = discover_musiccast(timeout=3)
        if hosts:
            mc = hosts[0]
            logging.info(
                __("Auto-selecting MusicCast %s", mc["name"])
            )
            self._try_mcast_connect(mc["address"], mc["port"])
        else:
            logging.info(__("No MusicCast replacement found, keeping saved config"))

    def _show_selector(self, hosts, target="adb"):
        self._show_darken()

        base_size = self._cfg.get("font", {}).get("size", 13)
        self._selector = HostSelector(hosts, base_size, None, self.centralWidget())

        if target == "musiccast":
            self._selector.selected.connect(self._on_mcast_selected)
        else:
            self._selector.selected.connect(self._on_adb_selected_wrapper)

        self._selector.setGeometry(self.centralWidget().rect())
        self._selector.show()
        self._selector.raise_()

    def _on_adb_selected_wrapper(self, host_key, host_info):
        self._on_adb_selected(host_info)

    def _on_adb_selected(self, host_info):
        self._hide_darken()
        if self._selector:
            self._selector.hide()
            self._selector.deleteLater()
            self._selector = None
        if host_info.get("serial"):
            logging.info(__("Selected ADB USB %s", host_info["name"]))
        else:
            logging.info(
                __("Selected ADB %s (%s:%d)",
                   host_info["name"], host_info["address"], host_info["port"])
            )
        self._try_adb_connect(host_info, host_info.get("name"))

    def _on_mcast_selected(self, host_key, host_info):
        self._hide_darken()
        if self._selector:
            self._selector.hide()
            self._selector.deleteLater()
            self._selector = None
        logging.info(
            __("Selected MusicCast %s (%s:%d)",
               host_info["name"], host_info["address"], host_info["port"])
        )
        self._try_mcast_connect(host_info["address"], host_info["port"])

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
        logging.info(__("Application started"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pair", action="store_true",
                        help="Not used with ADB mode")
    args = parser.parse_args()

    app = QApplication(sys.argv)
    app.setApplicationName("ATVFront")
    icon_path = Path(__file__).parent / "android.svg"
    app.setWindowIcon(QIcon(str(icon_path)))
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
