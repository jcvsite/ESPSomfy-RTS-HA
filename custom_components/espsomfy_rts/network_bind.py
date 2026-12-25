"""Multi-NIC network interface helpers for ESPSomfy RTS.

When Home Assistant has multiple network cards (e.g. a Proxmox VM with two
NICs), Linux's routing table may send traffic for the hub out an interface that
cannot reach it. On Linux we can probe Home Assistant's other interfaces with
``SO_BINDTODEVICE`` and bind both HTTP (aiohttp) and WebSocket (websocket-client)
connections to whichever interface reaches the hub.
"""

from __future__ import annotations

import asyncio
import socket
import sys
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from typing import Any, TypeVar

_T = TypeVar("_T")

# Linux socket option SO_BINDTODEVICE (25 on x86/arm/arm64; exposed directly on
# socket in Python 3.12+ on Linux).
SO_BINDTODEVICE: int | None = getattr(
    socket, "SO_BINDTODEVICE", 25 if sys.platform.startswith("linux") else None
)

# Linux IFNAMSIZ is 16 bytes including the trailing NUL byte.
_MAX_IFNAME_BYTES = 15

# Loopback and container-internal interfaces that should not be probed.
_SKIP_EXACT = frozenset({"lo", "hassio"})
_SKIP_PREFIXES = ("docker", "veth")


def is_valid_interface_name(name: Any) -> bool:
    """Return True when ``name`` is a valid Linux interface name."""
    if (
        not isinstance(name, str)
        or not name
        or "\x00" in name
        or "/" in name
        or any(ch.isspace() for ch in name)
    ):
        return False
    encoded = name.encode("utf-8", errors="strict")
    return 1 <= len(encoded) <= _MAX_IFNAME_BYTES


def _should_skip_interface(name: str) -> bool:
    """Skip loopback and container-internal virtual interfaces."""
    return name in _SKIP_EXACT or name.startswith(_SKIP_PREFIXES)


def _ordered_adapters(
    adapters: Iterable[Mapping[str, Any]] | None,
) -> list[Mapping[str, Any]]:
    """Filter and order HA network adapters by priority."""
    if not adapters:
        return []

    buckets: tuple[
        list[Mapping[str, Any]],
        list[Mapping[str, Any]],
        list[Mapping[str, Any]],
    ] = ([], [], [])
    seen: set[str] = set()

    for adapter in adapters:
        name = adapter.get("name")
        if not is_valid_interface_name(name) or _should_skip_interface(name):
            continue
        if not adapter.get("ipv4") and not adapter.get("ipv6"):
            continue
        if name in seen:
            continue
        seen.add(name)

        enabled = bool(adapter.get("enabled"))
        default = bool(adapter.get("default"))
        if enabled and default:
            buckets[0].append(adapter)
        elif enabled:
            buckets[1].append(adapter)
        else:
            buckets[2].append(adapter)

    return buckets[0] + buckets[1] + buckets[2]


def candidate_interfaces(
    adapters: Iterable[Mapping[str, Any]] | None,
) -> list[str]:
    """Extract ordered candidate interface names from HA's network adapters.

    Priority:
      1. Enabled default adapter(s)
      2. Other enabled adapters
      3. Remaining non-loopback adapters that have at least one IP address
         (in case HA's auto-config only enabled one of two NICs)
    """
    return [str(adapter["name"]) for adapter in _ordered_adapters(adapters)]


def adapter_choices(
    adapters: Iterable[Mapping[str, Any]] | None,
) -> list[tuple[str, str]]:
    """Return ``(interface_name, display_label)`` tuples for UI selectors.

    Includes configured IPv4 (or IPv6) addresses next to the adapter name so
    users on multi-NIC hosts can tell adapters apart (e.g.
    ``enp6s18 (192.168.1.85)``).
    """
    choices: list[tuple[str, str]] = []
    for adapter in _ordered_adapters(adapters):
        name = str(adapter["name"])
        ips = [
            str(entry["address"])
            for entry in (adapter.get("ipv4") or ())
            if isinstance(entry, Mapping) and entry.get("address")
        ]
        if not ips:
            ips = [
                str(entry["address"])
                for entry in (adapter.get("ipv6") or ())
                if isinstance(entry, Mapping) and entry.get("address")
            ]
        label = f"{name} ({', '.join(ips)})" if ips else name
        choices.append((name, label))
    return choices


def parse_interface_selection(selection: Any) -> tuple[str, str | None]:
    """Parse a UI interface selection into ``(mode, interface_name)``.

    Returns ``("auto", None)`` for automatic mode or ``("manual", iface)`` for
    a pinned interface. Raises ``ValueError`` for invalid interface names.
    """
    if selection is None:
        return ("auto", None)
    if not isinstance(selection, str):
        raise TypeError(f"Invalid network interface selection: {selection!r}")
    value = selection.strip()
    if not value or value.lower() == "auto":
        return ("auto", None)
    if not is_valid_interface_name(value):
        raise ValueError(f"Invalid network interface name: {value!r}")
    return ("manual", value)


def fallback_system_interfaces() -> list[str]:
    """List non-loopback OS interface names when HA network data is unavailable."""
    if not hasattr(socket, "if_nameindex"):
        return []
    out: list[str] = []
    seen: set[str] = set()
    try:
        entries = socket.if_nameindex()
    except OSError:
        return []
    for _idx, name in entries:
        if (
            is_valid_interface_name(name)
            and not _should_skip_interface(name)
            and name not in seen
        ):
            seen.add(name)
            out.append(name)
    return out


def bind_socket_to_interface(sock: socket.socket, interface: str) -> None:
    """Bind ``sock`` to ``interface`` using Linux ``SO_BINDTODEVICE``."""
    if SO_BINDTODEVICE is None:
        raise OSError("SO_BINDTODEVICE is not supported on this platform")
    if not is_valid_interface_name(interface):
        raise ValueError(f"Invalid network interface name: {interface!r}")
    sock.setsockopt(
        socket.SOL_SOCKET,
        SO_BINDTODEVICE,
        interface.encode("utf-8") + b"\x00",
    )


def make_socket_factory(interface: str) -> Callable[[Any], socket.socket]:
    """Return an ``aiohttp.TCPConnector`` socket_factory bound to ``interface``."""
    if not is_valid_interface_name(interface):
        raise ValueError(f"Invalid network interface name: {interface!r}")

    def _socket_factory(addr_info: Any) -> socket.socket:
        family, type_, proto = addr_info[0], addr_info[1], addr_info[2]
        sock = socket.socket(family=family, type=type_, proto=proto)
        try:
            sock.setblocking(False)
            bind_socket_to_interface(sock, interface)
        except Exception:
            sock.close()
            raise
        return sock

    return _socket_factory


def ws_sockopt_for_interface(
    interface: str | None,
) -> list[tuple[int, int, bytes]] | None:
    """Return ``websocket-client`` ``sockopt`` tuples for ``interface``, or None."""
    if (
        not interface
        or SO_BINDTODEVICE is None
        or not is_valid_interface_name(interface)
    ):
        return None
    return [
        (socket.SOL_SOCKET, SO_BINDTODEVICE, interface.encode("utf-8") + b"\x00")
    ]


async def async_probe_interfaces(
    interfaces: Sequence[str | None],
    probe_fn: Callable[[str | None], Awaitable[_T | None]],
) -> tuple[str | None, _T] | None:
    """Probe ``interfaces`` in parallel and return the first ``(iface, result)``.

    Once one probe succeeds (returns non-None), remaining probes are cancelled
    and awaited so their temporary sessions and sockets close cleanly.
    """
    if not interfaces:
        return None

    async def _run(iface: str | None) -> tuple[str | None, _T | None]:
        try:
            result = await probe_fn(iface)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            return (iface, None)
        return (iface, result)

    pending: set[asyncio.Task[tuple[str | None, _T | None]]] = {
        asyncio.create_task(_run(iface)) for iface in interfaces
    }
    try:
        while pending:
            done, pending = await asyncio.wait(
                pending, return_when=asyncio.FIRST_COMPLETED
            )
            for task in done:
                iface, result = task.result()
                if result is not None:
                    return (iface, result)
        return None
    finally:
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
