import ipaddress
import socket


def wake_on_lan(mac, ip_hint=None):
    mac_bytes = bytes.fromhex(mac.replace(":", "").replace("-", ""))
    magic = b"\xff" * 6 + mac_bytes * 16

    broadcasts = ["255.255.255.255"]

    if ip_hint:
        try:
            net = ipaddress.IPv4Network(ip_hint + "/24", strict=False)
            broadcasts.append(str(net.broadcast_address))
        except ValueError:
            pass

    for bcast in broadcasts:
        for port in (9, 7):
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                sock.sendto(magic, (bcast, port))
            finally:
                sock.close()
