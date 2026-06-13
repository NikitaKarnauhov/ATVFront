import sys
import argparse
import logging
from pathlib import Path

import androidtvremote2  # noqa: load C extensions before Qt

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QListWidget, QListWidgetItem,
    QVBoxLayout, QWidget,
)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QColor, QPixmap, QPainter, QBrush

from config import init_config, load_config, save_config, cert_path, key_path
from discovery import discover_hosts, resolve_mac
from host_selector import HostSelector
from client import RemoteClient
from wol import wake_on_lan
from pairing_overlay import PairingOverlay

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


class MainWindow(QMainWindow):
    WOL_RETRY_DELAY = 6000    # ms
    CONNECT_TIMEOUT = 8000    # ms

    _KEY_MAP = {
        Qt.Key_Up: "KEYCODE_DPAD_UP",
        Qt.Key_Down: "KEYCODE_DPAD_DOWN",
        Qt.Key_Left: "KEYCODE_DPAD_LEFT",
        Qt.Key_Right: "KEYCODE_DPAD_RIGHT",
        Qt.Key_Return: "KEYCODE_DPAD_CENTER",
        Qt.Key_Enter: "KEYCODE_DPAD_CENTER",
        Qt.Key_Space: "KEYCODE_DPAD_CENTER",
        Qt.Key_Backspace: "KEYCODE_BACK",
        Qt.Key_Escape: "KEYCODE_BACK",
        Qt.Key_Home: "KEYCODE_HOME",
        Qt.Key_Menu: "KEYCODE_MENU",
        Qt.Key_PageUp: "KEYCODE_CHANNEL_UP",
        Qt.Key_PageDown: "KEYCODE_CHANNEL_DOWN",
        Qt.Key.Key_VolumeUp: "KEYCODE_VOLUME_UP",
        Qt.Key.Key_VolumeDown: "KEYCODE_VOLUME_DOWN",
        Qt.Key.Key_VolumeMute: "KEYCODE_VOLUME_MUTE",
        Qt.Key.Key_MediaPlay: "KEYCODE_MEDIA_PLAY",
        Qt.Key.Key_MediaPause: "KEYCODE_MEDIA_PAUSE",
        Qt.Key.Key_MediaTogglePlayPause: "KEYCODE_MEDIA_PLAY_PAUSE",
        Qt.Key.Key_MediaStop: "KEYCODE_MEDIA_STOP",
        Qt.Key.Key_MediaNext: "KEYCODE_MEDIA_NEXT",
        Qt.Key.Key_MediaPrevious: "KEYCODE_MEDIA_PREVIOUS",
    }

    def __init__(self, pair_only=False):
        super().__init__()
        self._pair_only = pair_only
        self.setWindowTitle("Android TV")
        self.resize(900, 600)

        self._cfg = init_config()
        self._selector = None
        self._darken = None
        self._client = None
        self._pairing = None
        self._failed_hosts = set()
        self._pending_connect = None
        self._from_selector = False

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
        if self._client:
            self._client.shutdown()
            self._client.deleteLater()
            self._client = None
        super().closeEvent(event)

    def eventFilter(self, obj, event):
        from PySide6.QtCore import QEvent
        if event.type() == QEvent.KeyPress:
            if self._pairing and self._pairing.isVisible():
                return super().eventFilter(obj, event)
            if self._selector and self._selector.isVisible():
                return super().eventFilter(obj, event)
            if self._client and self._client._remote:
                self._forward_key(event)
                return True
        return super().eventFilter(obj, event)

    def _forward_key(self, event):
        key_code = self._KEY_MAP.get(event.key())
        if key_code:
            self._client.send_key(key_code)
            return
        ch = event.text().upper()
        if ch and "A" <= ch <= "Z":
            self._client.send_key(f"KEYCODE_{ch}")
        elif ch and "0" <= ch <= "9":
            self._client.send_key(f"KEYCODE_{ch}")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        rect = self.centralWidget().rect()
        if self._darken and self._darken.isVisible():
            self._darken.setGeometry(rect)
        if self._selector and self._selector.isVisible():
            self._selector.setGeometry(rect)
        if self._pairing and self._pairing.isVisible():
            self._pairing.setGeometry(rect)

    def _check_host(self):
        if self._pair_only:
            logging.info("Re-pair mode — skipping saved host")
            self._discover_and_select()
            return

        host = self._cfg.get("host", "")
        if host:
            parts = host.split(":")
            self._try_connect(host, {
                "name": host,
                "address": parts[0],
                "port": int(parts[1]) if len(parts) > 1 else 6466,
            })
            return

        self._discover_and_select()

    def _discover_and_select(self, failed_hosts=None):
        logging.info("Discovering devices (timeout %ss)...",
                      self._cfg.get("discovery_timeout", 5))
        hosts = discover_hosts(self._cfg.get("discovery_timeout", 5))

        for h in hosts:
            logging.info("Found %s at %s:%d", h["name"], h["address"], h["port"])

        if not hosts:
            logging.warning("No devices found on the network")
        elif len(hosts) == 1:
            self._on_host_selected(
                f"{hosts[0]['address']}:{hosts[0]['port']}", hosts[0]
            )
        else:
            self._show_selector(hosts, failed_hosts or self._failed_hosts)

    def _try_connect(self, host_key, host_info, is_retry=False, from_selector=False):
        self._pending_connect = (host_key, host_info)
        self._from_selector = from_selector
        ip = host_info["address"]
        port = host_info.get("port", 6466)

        if not is_retry:
            logging.info("Connecting to %s:%d...", ip, port)

        if self._client:
            self._client.shutdown()
            self._client.deleteLater()

        self._client = RemoteClient(
            client_name=self._cfg.get("client_name", "ATVFront"),
            certfile=cert_path(),
            keyfile=key_path(),
            host=ip,
            port=port,
        )
        self._client.connected.connect(self._on_connect_success)
        self._client.connection_failed.connect(self._on_connect_failed)
        self._client.connect_to()

        QTimer.singleShot(self.CONNECT_TIMEOUT, self._check_connect_result)

    def _check_connect_result(self):
        if not self._pending_connect:
            return
        if self._client and self._client._runner and self._client._runner.isRunning():
            try:
                self._client.connection_failed.disconnect()
            except RuntimeError:
                pass
            self._client.connection_failed.connect(
                lambda msg: self._handle_connect_failure("connection_timeout")
            )

    def _on_connect_success(self):
        self._pending_connect = None
        logging.info("Connected")

    def _on_connect_failed(self, reason):
        if not self._pending_connect:
            return
        host_key, host_info = self._pending_connect
        self._handle_connect_failure(reason)

    def _handle_connect_failure(self, reason):
        if not self._pending_connect:
            return
        host_key, host_info = self._pending_connect
        self._pending_connect = None
        from_selector = self._from_selector
        self._from_selector = False

        mac = self._cfg.get("mac", "")

        if reason == "cannot_connect":
            logging.warning("Device unreachable — connection refused or network error")
        elif reason == "connection_timeout":
            logging.warning("Device unresponsive — no reply within timeout")
        elif reason == "invalid_auth":
            logging.warning("Authentication rejected — device unpaired or cert expired")
            if from_selector:
                self._pending_connect = (host_key, host_info)
                self._start_pairing(host_info)
                return
        elif reason == "connection_closed":
            logging.warning("Connection closed by device after handshake")
        else:
            logging.warning("Connection failed: %s", reason)

        if reason in ("cannot_connect", "connection_timeout") and mac:
            logging.info("Sending Wake-on-LAN to %s...", mac)
            wake_on_lan(mac, host_info["address"])
            self._cfg["host"] = host_key
            save_config(self._cfg)
            QTimer.singleShot(self.WOL_RETRY_DELAY,
                              lambda: self._retry_connect(host_key, host_info))
        else:
            self._finalize_failure(host_key)

    def _retry_connect(self, host_key, host_info):
        logging.info("Retrying connection after WoL...")
        self._try_connect(host_key, host_info, is_retry=True)

    def _finalize_failure(self, host_key):
        self._cfg["host"] = ""
        self._cfg["mac"] = ""
        save_config(self._cfg)
        self._failed_hosts.add(host_key)
        self._discover_and_select([host_key])

    def _start_pairing(self, host_info):
        self._show_darken()

        central = self.centralWidget()
        rect = central.rect()

        self._pairing = PairingOverlay(6, host_info.get("name", ""), central)
        self._pairing.code_entered.connect(self._on_pairing_code)
        self._pairing.cancelled.connect(self._on_pairing_cancelled)
        self._pairing.setGeometry(rect)
        self._pairing.show()
        self._pairing.raise_()

        ip = host_info["address"]
        port = host_info.get("port", 6466)

        if self._client:
            self._client.shutdown()
            self._client.deleteLater()

        self._client = RemoteClient(
            client_name=self._cfg.get("client_name", "ATVFront"),
            certfile=cert_path(),
            keyfile=key_path(),
            host=ip,
            port=port,
        )
        self._client.pairing_ready.connect(self._on_pairing_ready)
        self._client.pairing_failed.connect(self._on_pairing_failed)
        self._client.start_pairing()

    def _on_pairing_ready(self):
        logging.info("Pairing code displayed on TV — enter it below")

    def _on_pairing_code(self, code):
        if not self._pairing:
            return
        logging.info("Pairing with code: %s", code)
        self._client.pairing_done.connect(self._on_pairing_done)
        self._client.pairing_failed.disconnect()
        self._client.pairing_failed.connect(self._on_pairing_failed)
        self._client.finish_pairing(code)

    def _on_pairing_done(self):
        logging.info("Pairing successful")
        self._hide_pairing()
        if self._pending_connect:
            host_key, host_info = self._pending_connect
            self._pending_connect = None
            self._cfg["host"] = host_key
            save_config(self._cfg)
            QTimer.singleShot(500, lambda: self._try_connect(host_key, host_info))

    def _on_pairing_failed(self, error):
        logging.warning("Pairing failed: %s", error)
        self._hide_pairing()
        if self._pending_connect:
            host_key = self._pending_connect[0]
            self._pending_connect = None
            self._finalize_failure(host_key)

    def _on_pairing_cancelled(self):
        logging.info("Pairing cancelled")
        self._hide_pairing()
        if self._pending_connect:
            host_key = self._pending_connect[0]
            self._pending_connect = None
            self._finalize_failure(host_key)

    def _hide_pairing(self):
        if self._pairing:
            self._pairing.hide()
            self._pairing.deleteLater()
            self._pairing = None
        self._hide_darken()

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

    def _show_selector(self, hosts, failed_hosts=None):
        self._show_darken()

        base_size = self._cfg.get("font", {}).get("size", 13)
        self._selector = HostSelector(hosts, base_size, failed_hosts, self.centralWidget())
        self._selector.selected.connect(self._on_host_selected)
        self._selector.setGeometry(self.centralWidget().rect())
        self._selector.show()
        self._selector.raise_()

    def _on_host_selected(self, host_key, host_info):
        self._hide_darken()
        if self._selector:
            self._selector.hide()
            self._selector.deleteLater()
            self._selector = None
        self._failed_hosts.discard(host_key)
        self._cfg["host"] = host_key
        mac = resolve_mac(host_info["address"])
        if mac:
            self._cfg["mac"] = mac
            logging.info("Selected %s (%s) MAC %s", host_info["name"], host_key, mac)
        else:
            logging.info("Selected %s (%s)", host_info["name"], host_key)
        save_config(self._cfg)
        if self._pair_only:
            self._pending_connect = (host_key, host_info)
            self._cfg = init_config()  # reload
            self._cfg["host"] = host_key
            self._cfg["mac"] = mac
            logging.info("Starting pairing with %s", host_info["name"])
            self._start_pairing(host_info)
        else:
            self._try_connect(host_key, host_info, from_selector=True)

    def _add_samples(self):
        logging.info("Application started")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pair", action="store_true",
                        help="Skip connection, discover and re-pair from scratch")
    args = parser.parse_args()

    if args.pair:
        for p in (cert_path(), key_path()):
            try:
                Path(p).unlink(missing_ok=True)
            except OSError:
                pass
        cfg = init_config()
        cfg["host"] = ""
        cfg["mac"] = ""
        save_config(cfg)

    app = QApplication(sys.argv)
    window = MainWindow(pair_only=args.pair)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
