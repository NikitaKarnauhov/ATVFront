import logging
import socket
import re

log = logging.getLogger(__name__)

MCAST_GRP = "239.255.255.250"
MCAST_PORT = 1900
SSDP_TIMEOUT = 3


def discover_musiccast(timeout=5):
    msg = (
        "M-SEARCH * HTTP/1.1\r\n"
        "HOST: 239.255.255.250:1900\r\n"
        'MAN: "ssdp:discover"\r\n'
        "MX: 3\r\n"
        "ST: ssdp:all\r\n"
        "\r\n"
    ).encode()

    hosts = []
    seen = set()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    try:
        sock.sendto(msg, (MCAST_GRP, MCAST_PORT))
        deadline = __import__("time").monotonic() + timeout

        while True:
            remaining = deadline - __import__("time").monotonic()
            if remaining <= 0:
                break
            sock.settimeout(remaining)
            try:
                data, addr = sock.recvfrom(4096)
            except socket.timeout:
                break

            text = data.decode(errors="replace")
            server = ""
            location = ""
            for line in text.split("\r\n"):
                if line.lower().startswith("server:"):
                    server = line.split(":", 1)[1].strip()
                elif line.lower().startswith("location:"):
                    location = line.split(":", 1)[1].strip()

            if "Network_Module" not in server and "MusicCast" not in server:
                continue

            model = ""
            match = re.search(r"\(([^)]+)\)", server)
            if match:
                model = match.group(1)

            if addr[0] in seen:
                continue
            seen.add(addr[0])

            hosts.append({
                "name": model or "MusicCast",
                "address": addr[0],
                "port": 80,
                "type": "musiccast",
            })
    finally:
        sock.close()

    return hosts


class MusicCastClient:
    def __init__(self, host, port=80):
        self._host = host
        self._port = port
        self._base = f"http://{host}:{port}/YamahaExtendedControl/v1"

    def connect(self):
        import urllib.request
        try:
            req = urllib.request.Request(f"{self._base}/system/getDeviceInfo")
            urllib.request.urlopen(req, timeout=5)
            log.info("MusicCast connected to %s", self._host)
            return True
        except Exception:
            return False

    def send_key(self, key):
        cmd_map = {
            "KEY_UP": "system/sendIrCode?code=up",
            "KEY_DOWN": "system/sendIrCode?code=down",
            "KEY_LEFT": "system/sendIrCode?code=left",
            "KEY_RIGHT": "system/sendIrCode?code=right",
            "KEY_DPAD_CENTER": "system/sendIrCode?code=select",
            "KEY_BACK": "system/sendIrCode?code=return",
            "KEY_HOME": "system/sendIrCode?code=home",
            "KEY_MENU": "system/sendIrCode?code=option",
            "KEY_VOLUME_UP": "system/sendIrCode?code=volume_up",
            "KEY_VOLUME_DOWN": "system/sendIrCode?code=volume_down",
            "KEY_VOLUME_MUTE": "system/sendIrCode?code=mute",
            "KEY_MEDIA_PLAY": "system/sendIrCode?code=play",
            "KEY_MEDIA_PAUSE": "system/sendIrCode?code=pause",
            "KEY_MEDIA_PLAY_PAUSE": "system/sendIrCode?code=play_pause",
            "KEY_MEDIA_STOP": "system/sendIrCode?code=stop",
            "KEY_MEDIA_NEXT": "system/sendIrCode?code=skip_fwd",
            "KEY_MEDIA_PREVIOUS": "system/sendIrCode?code=skip_rev",
            "KEY_POWER": "system/sendIrCode?code=power",
        }

        path = cmd_map.get(key)
        if not path:
            return

        import urllib.request
        try:
            req = urllib.request.Request(f"{self._base}/{path}")
            urllib.request.urlopen(req, timeout=5)
            log.info("MusicCast sent %s", key)
        except Exception as e:
            log.warning("MusicCast key error: %s", e)

    def set_input(self, input_name):
        import urllib.request
        try:
            req = urllib.request.Request(
                f"{self._base}/main/setInput?input={input_name}"
            )
            urllib.request.urlopen(req, timeout=5)
            log.info("MusicCast input set to %s", input_name)
        except Exception as e:
            log.warning("MusicCast input error: %s", e)
