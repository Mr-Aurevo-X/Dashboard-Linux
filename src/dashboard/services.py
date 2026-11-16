# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Common port -> service names (curated, not exhaustive)."""
from __future__ import annotations

_BOTH = {
    20: "FTP-Data", 21: "FTP", 22: "SSH", 23: "Telnet", 25: "SMTP", 53: "DNS", 67: "DHCP", 68: "DHCP",
    80: "HTTP", 110: "POP3", 123: "NTP", 135: "RPC", 137: "NetBIOS", 138: "NetBIOS", 139: "NetBIOS",
    143: "IMAP", 161: "SNMP", 389: "LDAP", 445: "SMB", 465: "SMTPS", 514: "Syslog", 587: "SMTP",
    636: "LDAPS", 853: "DNS-over-TLS", 993: "IMAPS", 995: "POP3S", 1080: "SOCKS", 1194: "OpenVPN",
    1433: "MS SQL", 1723: "PPTP", 1883: "MQTT", 1900: "SSDP", 3074: "Xbox Live", 3306: "MySQL",
    3389: "RDP", 3478: "STUN", 3479: "STUN", 4070: "Spotify", 5060: "SIP", 5222: "XMPP",
    5228: "Google Play", 5353: "mDNS", 5355: "LLMNR", 5432: "PostgreSQL", 5900: "VNC",
    6379: "Redis", 8080: "HTTP-Alt", 8443: "HTTPS-Alt", 9001: "Tor", 9030: "Tor", 9050: "Tor",
    25565: "Minecraft", 27017: "MongoDB", 51820: "WireGuard",
}
_TCP = {443: "HTTPS", 1119: "Battle.net"}
_UDP = {443: "QUIC", 500: "IKE", 4500: "IPsec NAT-T", 3544: "Teredo"}
_RANGES = (
    (27015, 27050, "Steam"),
    (6881, 6889, "BitTorrent"),
    (50000, 50100, "Discord Voice"),
    (19302, 19309, "Google STUN"),
)


def service_for(proto: str, port: int) -> str:
    table = _TCP if proto == "tcp" else _UDP
    name = table.get(port) or _BOTH.get(port)
    if name:
        return name
    for lo, hi, label in _RANGES:
        if lo <= port <= hi:
            return label
    return ""
