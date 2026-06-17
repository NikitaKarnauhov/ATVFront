from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel
from PySide6.QtCore import Qt, Signal

from i18n import _

TYPE_LABELS = {
    "adb": _("Android TV"),
    "adb_usb": _("Android TV (USB)"),
    "musiccast": _("MusicCast"),
}

TYPE_COLORS = {
    "adb": "#8AC4FF",
    "adb_usb": "#8AC4FF",
    "musiccast": "#FFB870",
}


class _HostButton(QWidget):
    def __init__(self, name, address, note, device_type, name_size, ip_size, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self._name_label = QLabel(name)
        self._ip_label = QLabel(address)
        self._note_label = None
        self._type_label = None

        self._name_label.setStyleSheet(
            f"font-size: {name_size}pt; font-weight: bold;"
            f" color: #D0D0D0; background: transparent;"
        )
        self._ip_label.setStyleSheet(
            f"font-size: {ip_size}pt; font-weight: normal;"
            f" color: #A0A0A0; background: transparent;"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 8, 20, 8)
        layout.setSpacing(2)
        layout.addWidget(self._name_label)
        layout.addWidget(self._ip_label)

        type_map = {
            "adb": ("Android TV", "#8AC4FF"),
            "musiccast": ("MusicCast", "#FFB870"),
        }
        type_text,         type_color = TYPE_COLORS.get(device_type, "#808080")
        type_size = max(ip_size - 1, 6)
        self._type_label = QLabel(TYPE_LABELS.get(device_type, device_type))
        self._type_label.setStyleSheet(
            f"font-size: {type_size}pt; font-weight: normal;"
            f" color: {type_color}; background: transparent;"
        )
        layout.addWidget(self._type_label)

        if note:
            note_size = max(ip_size - 1, 6)
            self._note_label = QLabel(note)
            self._note_label.setStyleSheet(
                f"font-size: {note_size}pt; font-weight: normal;"
                f" color: #E06060; background: transparent;"
            )
            layout.addWidget(self._note_label)
            self.setFixedSize(420, 100)
        else:
            self.setFixedSize(420, 84)

        self.setFocusPolicy(Qt.NoFocus)

    def set_selected(self, selected):
        if selected:
            self._name_label.setStyleSheet(
                self._name_label.styleSheet().replace("#D0D0D0", "#FFFFFF")
            )
            self._ip_label.setStyleSheet(
                self._ip_label.styleSheet().replace("#A0A0A0", "#E0E0E0")
            )
        else:
            self._name_label.setStyleSheet(
                self._name_label.styleSheet().replace("#FFFFFF", "#D0D0D0")
            )
            self._ip_label.setStyleSheet(
                self._ip_label.styleSheet().replace("#E0E0E0", "#A0A0A0")
            )


class HostSelector(QWidget):
    selected = Signal(str, dict)

    _BUTTON_STYLE = """
        _HostButton {
            background: rgba(255, 255, 255, 15);
            border: 2px solid rgba(255, 255, 255, 30);
            border-radius: 8px;
        }
        _HostButton[selected="true"] {
            background: #2BA7D7;
            border: 2px solid #5FC8F0;
        }
    """

    def __init__(self, hosts, base_font_size=13, failed_hosts=None, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet("HostSelector { background: rgba(0, 0, 0, 215); }")
        self._hosts = hosts
        self._buttons = []
        self._current = 0

        failed_hosts = failed_hosts or set()

        title_size = base_font_size + 3
        name_size = base_font_size + 1
        ip_size = max(base_font_size - 2, 7)

        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        layout.setSpacing(10)

        title = QLabel(_("Select a device:"))
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet(
            f"color: #A0A0A0; font-size: {title_size}pt;"
            f" font-weight: bold; padding-bottom: 12px;"
        )
        layout.addWidget(title)

        for host in hosts:
            host_key = f"{host['address']}:{host['port']}"
            note = _("Connection failed") if host_key in failed_hosts else ""
            btn = _HostButton(
                host["name"], host["address"], note,
                host.get("type", ""), name_size, ip_size,
            )
            btn.setStyleSheet(self._BUTTON_STYLE)
            layout.addWidget(btn)
            self._buttons.append(btn)

        layout.addStretch()

        self._update_selection()

    def showEvent(self, event):
        super().showEvent(event)
        self.setFocus()

    def hideEvent(self, event):
        super().hideEvent(event)

    def _update_selection(self):
        for i, btn in enumerate(self._buttons):
            selected = i == self._current
            btn.setProperty("selected", selected)
            btn.set_selected(selected)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key_Up:
            self._current = (self._current - 1) % len(self._buttons)
            self._update_selection()
        elif key == Qt.Key_Down:
            self._current = (self._current + 1) % len(self._buttons)
            self._update_selection()
        elif key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            host = self._hosts[self._current]
            host_key = f"{host['address']}:{host['port']}"
            self.selected.emit(host_key, host)
        else:
            super().keyPressEvent(event)
