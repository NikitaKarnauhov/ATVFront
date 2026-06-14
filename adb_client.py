import logging
import subprocess

log = logging.getLogger(__name__)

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
    def __init__(self, host, port=5555):
        self._host = host
        self._port = port
        self._target = f"{host}:{port}"
        self._connected = False

    def connect(self):
        result = subprocess.run(
            ["adb", "connect", self._target],
            capture_output=True, text=True, timeout=10,
        )
        log.info("adb connect: %s", result.stdout.strip())
        if "connected" in result.stdout.lower():
            self._connected = True
            return True
        if "already connected" in result.stdout.lower():
            self._connected = True
            return True
        return False

    def disconnect(self):
        subprocess.run(
            ["adb", "disconnect", self._target],
            capture_output=True, timeout=5,
        )

    def send_key(self, qt_key):
        code = _KEY_MAP.get(qt_key)
        if code is not None:
            self._keyevent(code)
            log.info("Sent ADB key %s (%d)", qt_key, code)

    def send_key_code(self, code):
        self._keyevent(code)
        log.info("Sent ADB key code %d", code)

    def send_char(self, char):
        code = _KEY_CHAR.get(char.upper())
        if code is not None:
            self._keyevent(code)
            log.info("Sent ADB key %s (%d)", char, code)

    def _keyevent(self, code):
        subprocess.run(
            ["adb", "-s", self._target, "shell", "input", "keyevent", str(code)],
            capture_output=True, timeout=5,
        )
