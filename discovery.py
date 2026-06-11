import subprocess
import time
from zeroconf import Zeroconf, ServiceBrowser, ServiceListener


SERVICE_TYPE = "_androidtvremote2._tcp.local."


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
    zc = Zeroconf()
    listener = _Listener()
    browser = ServiceBrowser(zc, SERVICE_TYPE, listener)

    time.sleep(timeout)

    seen = {}
    for name in listener._names:
        info = zc.get_service_info(SERVICE_TYPE, name)
        if info is None:
            continue
        display_name = name.replace(SERVICE_TYPE, "").rstrip(".")
        if display_name not in seen:
            seen[display_name] = info

    hosts = []
    for display_name, info in seen.items():
        addr = _prefer_ipv4(info.parsed_addresses())
        if addr is None:
            continue
        hosts.append({
            "name": display_name,
            "address": addr,
            "port": info.port,
        })

    browser.cancel()
    zc.close()
    return hosts


def resolve_mac(ip, ping=True):
    if ping:
        subprocess.run(
            ["ping", "-c1", "-W1", ip],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        time.sleep(0.2)

    try:
        with open("/proc/net/arp") as f:
            for line in f:
                parts = line.split()
                if parts and parts[0] == ip:
                    return parts[3].upper()
    except FileNotFoundError:
        pass
    return ""
