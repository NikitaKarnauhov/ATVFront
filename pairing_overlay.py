from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel, QVBoxLayout
from PySide6.QtCore import Qt, Signal

_PIN_CHARS = "0123456789ABCDEF"


class PairingOverlay(QWidget):
    code_entered = Signal(str)
    cancelled = Signal()

    def __init__(self, length=6, device_name="", parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(
            "PairingOverlay { background: rgba(0, 0, 0, 215); }"
        )

        self._length = length
        self._digits = [0] * length
        self._pos = 0
        self._labels = []

        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        layout.setSpacing(20)

        if device_name:
            name_label = QLabel(f"Pairing with: {device_name}")
            name_label.setAlignment(Qt.AlignCenter)
            name_label.setStyleSheet(
                "color: #D0D0D0; font-size: 14pt; font-weight: bold;"
            )
            layout.addWidget(name_label)

        title = QLabel("Enter pairing code shown on TV:")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet(
            "color: #A0A0A0; font-size: 18pt; font-weight: bold;"
        )
        layout.addWidget(title)

        row = QHBoxLayout()
        row.setAlignment(Qt.AlignCenter)
        row.setSpacing(12)

        label_w = 52 if length <= 6 else 46
        label_h = 68

        for _ in range(length):
            label = QLabel("0")
            label.setAlignment(Qt.AlignCenter)
            label.setFixedSize(label_w, label_h)
            label.setStyleSheet(
                "font-size: 24pt; font-weight: bold;"
                " color: #D0D0D0;"
                " background: rgba(255,255,255,10);"
                " border: 2px solid rgba(255,255,255,25);"
                " border-radius: 8px;"
            )
            row.addWidget(label)
            self._labels.append(label)

        layout.addLayout(row)

        hint = QLabel(
            "Up/Down: change   Left/Right: move"
            "   Enter: confirm   Escape: cancel"
        )
        hint.setAlignment(Qt.AlignCenter)
        hint.setStyleSheet("color: #808080; font-size: 11pt; padding-top: 8px;")
        layout.addWidget(hint)

        layout.addStretch()

        self._update_display()

    def showEvent(self, event):
        super().showEvent(event)
        self.setFocus()

    def _update_display(self):
        normal_style = (
            "font-size: 24pt; font-weight: bold;"
            " color: #D0D0D0;"
            " background: rgba(255,255,255,10);"
            " border: 2px solid rgba(255,255,255,25);"
            " border-radius: 8px;"
        )
        active_style = (
            "font-size: 24pt; font-weight: bold;"
            " color: #FFFFFF;"
            " background: #2BA7D7;"
            " border: 2px solid #5FC8F0;"
            " border-radius: 8px;"
        )
        for i in range(self._length):
            ch = _PIN_CHARS[self._digits[i]]
            self._labels[i].setText(ch)
            self._labels[i].setStyleSheet(
                active_style if i == self._pos else normal_style
            )

    def keyPressEvent(self, event):
        key = event.key()
        limit = len(_PIN_CHARS) - 1
        if key == Qt.Key_Up:
            self._digits[self._pos] = (self._digits[self._pos] + 1) % len(_PIN_CHARS)
            self._update_display()
        elif key == Qt.Key_Down:
            self._digits[self._pos] = (self._digits[self._pos] - 1) % len(_PIN_CHARS)
            self._update_display()
        elif key == Qt.Key_Right:
            self._pos = (self._pos + 1) % self._length
            self._update_display()
        elif key == Qt.Key_Left:
            self._pos = (self._pos - 1) % self._length
            self._update_display()
        elif key in (Qt.Key_Return, Qt.Key_Enter):
            code = "".join(_PIN_CHARS[d] for d in self._digits)
            self.code_entered.emit(code)
        elif key == Qt.Key_Escape:
            self.cancelled.emit()
        elif Qt.Key_0 <= key <= Qt.Key_9:
            self._digits[self._pos] = key - Qt.Key_0
            self._update_display()
        elif Qt.Key_A <= key <= Qt.Key_F:
            self._digits[self._pos] = key - Qt.Key_A + 10
            self._update_display()
        else:
            super().keyPressEvent(event)
