import logging
import re
import subprocess
import time
from zeroconf import Zeroconf, ServiceBrowser, ServiceListener

from musiccast import discover_musiccast

log = logging.getLogger(__name__)

ADB_SERVICE_TYPE = "_adb._tcp.local."


class _Listener(ServiceListener):
    def __init__(self):
        self._names = set()

    def add_service(self, zc, type_, name):
        self._names.add(name)

    def remove_service(self, zc, type_, name):
        self._names.discard(name)

    def update_service(self, zc, type_, name):
        pass


def _prefer_ipv4(addresses):
    for addr in addresses:
        if ":" not in addr:
            return addr
    return addresses[0] if addresses else None


def discover_hosts(timeout=5):
    hosts = []

    hosts.extend(_discover_adb_usb(timeout=3))
    hosts.extend(_discover_adb_mdns(timeout=timeout))

    mc_hosts = discover_musiccast(timeout=min(timeout, 5))
    hosts.extend(mc_hosts)

    return hosts


def _discover_adb_usb(timeout=3):
    hosts = []
    try:
        result = subprocess.run(
            ["adb", "devices", "-l"],
            capture_output=True, text=True, timeout=timeout,
        )
        for line in result.stdout.splitlines():
            line = line.strip()
            if not line or line.startswith("List"):
                continue
            if "unauthorized" in line:
                continue
            parts = line.split()
            if len(parts) < 2:
                continue
            serial = parts[0]
            name = serial
            match = re.search(r"model:(\S+)", line)
            if match:
                name = match.group(1)
            hosts.append({
                "name": name,
                "serial": serial,
                "address": "usb",
                "port": 0,
                "type": "adb_usb",
            })
        log.debug("USB devices: %s", hosts)
    except FileNotFoundError:
        log.warning("adb binary not found in PATH")
    except subprocess.TimeoutExpired:
        log.warning("adb devices -l timed out")
    except Exception as e:
        log.warning("USB discovery error: %s", e)
    return hosts


def _discover_adb_mdns(timeout=5):
    hosts = []

    zc = Zeroconf()
    listener = _Listener()
    browser = ServiceBrowser(zc, ADB_SERVICE_TYPE, listener)

    time.sleep(timeout)

    seen = {}
    for name in listener._names:
        info = zc.get_service_info(ADB_SERVICE_TYPE, name)
        if info is None:
            continue
        display_name = name.replace(ADB_SERVICE_TYPE, "").rstrip(".")
        if display_name not in seen:
            seen[display_name] = info

    for display_name, info in seen.items():
        addr = _prefer_ipv4(info.parsed_addresses())
        if addr is None:
            continue
        hosts.append({
            "name": display_name,
            "address": addr,
            "port": info.port or 5555,
            "type": "adb",
        })

    browser.cancel()
    zc.close()

    return hosts
