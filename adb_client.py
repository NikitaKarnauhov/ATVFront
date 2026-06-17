import logging
import subprocess

from ppadb.client import Client as AdbServer
from i18n import __

log = logging.getLogger(__name__)

_SERVER = None


def _ensure_server():
    global _SERVER
    if _SERVER is not None:
        return _SERVER
    try:
        _SERVER = AdbServer("127.0.0.1", 5037)
        _SERVER.version()
        return _SERVER
    except Exception:
        pass

    log.info(__("Starting ADB server..."))
    subprocess.run(["adb", "start-server"], capture_output=True, timeout=10)
    import time
    for _ in range(10):
        try:
            _SERVER = AdbServer("127.0.0.1", 5037)
            _SERVER.version()
            return _SERVER
        except Exception:
            time.sleep(0.5)
    _SERVER = AdbServer("127.0.0.1", 5037)
    return _SERVER

_KEY_MAP = {
    "KEY_UP": 19,
    "KEY_DOWN": 20,
    "KEY_LEFT": 21,
    "KEY_RIGHT": 22,
    "KEY_DPAD_CENTER": 23,
    "KEY_ENTER": 66,
    "KEY_BACK": 4,
    "KEY_HOME": 3,
    "KEY_MENU": 82,
    "KEY_PAGE_UP": 92,
    "KEY_PAGE_DOWN": 93,
    "KEY_VOLUME_UP": 24,
    "KEY_VOLUME_DOWN": 25,
    "KEY_VOLUME_MUTE": 164,
    "KEY_MEDIA_PLAY": 126,
    "KEY_MEDIA_PAUSE": 127,
    "KEY_MEDIA_PLAY_PAUSE": 85,
    "KEY_MEDIA_STOP": 86,
    "KEY_MEDIA_NEXT": 87,
    "KEY_MEDIA_PREVIOUS": 88,
}

_KEY_CHAR = {
    "A": 29, "B": 30, "C": 31, "D": 32, "E": 33, "F": 34, "G": 35,
    "H": 36, "I": 37, "J": 38, "K": 39, "L": 40, "M": 41, "N": 42,
    "O": 43, "P": 44, "Q": 45, "R": 46, "S": 47, "T": 48, "U": 49,
    "V": 50, "W": 51, "X": 52, "Y": 53, "Z": 54,
    "0": 7, "1": 8, "2": 9, "3": 10, "4": 11,
    "5": 12, "6": 13, "7": 14, "8": 15, "9": 16,
    " ": 62, "*": 17, "#": 18, ",": 55, ".": 56,
}


class AdbClient:
    def __init__(self, serial=None, host=None, port=5555):
        self._serial = serial
        self._host = host
        self._port = port
        self._target = serial or f"{host}:{port}"
        self._device = None

    def connect(self):
        server = _ensure_server()
        if self._serial:
            self._device = server.device(self._serial)
            if self._device:
                log.info(__("Connected to %s", self._target))
                return True
            return False
        try:
            ok = server.remote_connect(self._host, self._port)
            if ok:
                self._device = server.device(self._target)
                if self._device:
                    log.info(__("Connected to %s", self._target))
                    return True
        except Exception as e:
            log.warning(__("Connect error: %s", e))
        return False

    def disconnect(self):
        if self._host:
            try:
                _ensure_server().remote_disconnect(self._target)
            except Exception:
                pass
        self._device = None

    def get_device_name(self):
        if not self._device:
            return ""
        try:
            brand = self._device.shell("getprop ro.product.brand").strip()
            model = self._device.shell("getprop ro.product.model").strip()
            if brand and model:
                return f"{brand} {model}"
            elif model:
                return model
        except Exception:
            pass
        return ""

    def send_key(self, qt_key):
        code = _KEY_MAP.get(qt_key)
        if code is not None:
            self._keyevent(code)

    def send_key_code(self, code):
        self._keyevent(code)

    def send_char(self, char):
        code = _KEY_CHAR.get(char.upper())
        if code is not None:
            self._keyevent(code)

    def _send_key_event(self, code):
        if not self._device:
            return False
        try:
            self._device.shell(f"input keyevent {code}")
            return True
        except Exception as e:
            log.debug(__("Keyevent error: %s", e))
            return False

    def _keyevent(self, code):
        if self._send_key_event(code):
            return
        self.disconnect()
        log.info(__("ADB reconnecting..."))
        if self.connect():
            log.info(__("ADB reconnected"))
            self._send_key_event(code)
        else:
            log.warning(__("ADB reconnection failed"))
