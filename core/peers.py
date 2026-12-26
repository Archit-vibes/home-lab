"""Which peers may use the app while the auth stub is in place (R-203, C-07)."""

from __future__ import annotations

import ipaddress
import socket
import struct
from pathlib import Path

ROUTE_TABLE = Path("/proc/net/route")
CONTAINER_MARKER = Path("/.dockerenv")  # Docker puts it in every container
_UP_AND_GATEWAY = 0x3


def default_gateway(route_table: Path | None = None) -> str | None:
    """The IPv4 default gateway from the Linux route table. None, so nothing extra is trusted, when in doubt.

    This system's own table counts only inside a container: elsewhere the gateway is the LAN router.
    """
    if route_table is None:
        if not CONTAINER_MARKER.exists():
            return None
        route_table = ROUTE_TABLE
    try:
        lines = route_table.read_text(encoding="ascii").splitlines()[1:]
        for line in lines:
            fields = line.split()
            destination, gateway, flags, mask = fields[1], fields[2], int(fields[3], 16), fields[7]
            if int(destination, 16) or int(mask, 16) or flags & _UP_AND_GATEWAY != _UP_AND_GATEWAY:
                continue
            address = socket.inet_ntoa(struct.pack("<L", int(gateway, 16)))
            return address if address != "0.0.0.0" else None
    except (OSError, ValueError, IndexError, struct.error):
        return None
    return None


def is_local_peer(peer: str | None, gateway: str | None) -> bool:
    """Loopback, or the container's default gateway (how Docker shows the host)."""
    if peer is None:
        return False
    try:
        address = ipaddress.ip_address(peer)
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    return address.is_loopback or (gateway is not None and str(address) == gateway)
