"""Tests for multi-NIC interface selection and probing (network_bind.py).

Loads network_bind.py by path: the package __init__ needs Home Assistant, this
module doesn't. Run: python -m pytest tests
"""

from __future__ import annotations

import asyncio
import importlib.util
import socket
from pathlib import Path

import pytest

_PATH = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "espsomfy_rts"
    / "network_bind.py"
)
_spec = importlib.util.spec_from_file_location("espsomfy_network_bind", _PATH)
network_bind = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(network_bind)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("enp6s18", True),
        ("eth0", True),
        ("br0", True),
        ("a" * 15, True),
        ("a" * 16, False),
        ("", False),
        ("eth0\x00", False),
        ("eth 0", False),
        ("eth/0", False),
        (None, False),
        (123, False),
    ],
)
def test_is_valid_interface_name(name, expected):
    assert network_bind.is_valid_interface_name(name) is expected


def test_candidate_interfaces_orders_and_filters():
    adapters = [
        {"name": "lo", "enabled": True, "default": False, "ipv4": [{"address": "127.0.0.1"}], "ipv6": []},
        {"name": "hassio", "enabled": True, "default": False, "ipv4": [{"address": "172.30.32.1"}], "ipv6": []},
        {"name": "docker0", "enabled": True, "default": False, "ipv4": [{"address": "172.17.0.1"}], "ipv6": []},
        {"name": "veth99aa", "enabled": True, "default": False, "ipv4": [{"address": "172.30.33.1"}], "ipv6": []},
        {"name": "enp6s20", "enabled": True, "default": False, "ipv4": [], "ipv6": []},
        {"name": "enp6s19", "enabled": False, "default": False, "ipv4": [{"address": "192.168.3.74"}], "ipv6": []},
        {"name": "br0", "enabled": True, "default": False, "ipv4": [{"address": "10.0.0.2"}], "ipv6": []},
        {"name": "enp6s18", "enabled": True, "default": True, "ipv4": [{"address": "192.168.1.85"}], "ipv6": []},
        # Duplicate entry should be ignored
        {"name": "enp6s18", "enabled": True, "default": True, "ipv4": [{"address": "192.168.1.85"}], "ipv6": []},
    ]
    assert network_bind.candidate_interfaces(adapters) == [
        "enp6s18",
        "br0",
        "enp6s19",
    ]


def test_candidate_interfaces_accepts_ipv6_only_and_handles_empty():
    assert network_bind.candidate_interfaces(None) == []
    assert network_bind.candidate_interfaces([]) == []
    adapters = [
        {"name": "eth0", "enabled": True, "default": True, "ipv4": [], "ipv6": [{"address": "fe80::1"}]},
    ]
    assert network_bind.candidate_interfaces(adapters) == ["eth0"]


def test_adapter_choices_includes_ips_in_priority_order():
    adapters = [
        {"name": "enp6s19", "enabled": False, "default": False, "ipv4": [{"address": "192.168.3.74"}], "ipv6": []},
        {"name": "enp6s18", "enabled": True, "default": True, "ipv4": [{"address": "192.168.1.85"}], "ipv6": []},
        {"name": "eth2", "enabled": True, "default": False, "ipv4": [], "ipv6": [{"address": "fe80::2"}]},
        {"name": "lo", "enabled": True, "default": False, "ipv4": [{"address": "127.0.0.1"}], "ipv6": []},
    ]
    assert network_bind.adapter_choices(adapters) == [
        ("enp6s18", "enp6s18 (192.168.1.85)"),
        ("eth2", "eth2 (fe80::2)"),
        ("enp6s19", "enp6s19 (192.168.3.74)"),
    ]


@pytest.mark.parametrize(
    ("selection", "expected"),
    [
        (None, ("auto", None)),
        ("", ("auto", None)),
        ("   ", ("auto", None)),
        ("auto", ("auto", None)),
        ("AUTO", ("auto", None)),
        ("enp6s18", ("manual", "enp6s18")),
        ("  enp6s18  ", ("manual", "enp6s18")),
    ],
)
def test_parse_interface_selection_valid(selection, expected):
    assert network_bind.parse_interface_selection(selection) == expected


@pytest.mark.parametrize("bad", ["bad nic", "eth/0", "a" * 16])
def test_parse_interface_selection_invalid(bad):
    with pytest.raises(ValueError):
        network_bind.parse_interface_selection(bad)


def test_parse_interface_selection_invalid_type():
    with pytest.raises(TypeError):
        network_bind.parse_interface_selection(42)


def test_ws_sockopt_for_interface(monkeypatch):
    monkeypatch.setattr(network_bind, "SO_BINDTODEVICE", 25)
    assert network_bind.ws_sockopt_for_interface("enp6s18") == [
        (socket.SOL_SOCKET, 25, b"enp6s18\x00")
    ]
    assert network_bind.ws_sockopt_for_interface(None) is None
    assert network_bind.ws_sockopt_for_interface("") is None
    assert network_bind.ws_sockopt_for_interface("a" * 16) is None

    monkeypatch.setattr(network_bind, "SO_BINDTODEVICE", None)
    assert network_bind.ws_sockopt_for_interface("enp6s18") is None


def test_make_socket_factory_binds_and_cleans_up_on_error(monkeypatch):
    class FakeSocket:
        def __init__(self, family, type, proto):
            self.args = (family, type, proto)
            self.blocking = True
            self.opts = []
            self.closed = False

        def setblocking(self, flag):
            self.blocking = flag

        def setsockopt(self, level, optname, value):
            self.opts.append((level, optname, value))

        def close(self):
            self.closed = True

    monkeypatch.setattr(network_bind, "SO_BINDTODEVICE", 25)
    monkeypatch.setattr(network_bind.socket, "socket", FakeSocket)

    factory = network_bind.make_socket_factory("enp6s18")
    sock = factory((socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.3.44", 8081)))
    assert sock.args == (socket.AF_INET, socket.SOCK_STREAM, 6)
    assert sock.blocking is False
    assert sock.opts == [(socket.SOL_SOCKET, 25, b"enp6s18\x00")]
    assert sock.closed is False

    created: list[FakeSocket] = []

    class FailingSocket(FakeSocket):
        def __init__(self, family, type, proto):
            super().__init__(family, type, proto)
            created.append(self)

        def setsockopt(self, level, optname, value):
            raise PermissionError("CAP_NET_RAW required")

    monkeypatch.setattr(network_bind.socket, "socket", FailingSocket)
    with pytest.raises(PermissionError):
        factory((socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.3.44", 8081)))
    assert len(created) == 1
    assert created[0].closed is True

    with pytest.raises(ValueError):
        network_bind.make_socket_factory("")


def test_async_probe_returns_first_winner_and_cancels_slow_probe():
    cancelled = False

    async def probe(iface: str | None):
        nonlocal cancelled
        if iface == "enp6s19":
            try:
                await asyncio.sleep(10)
            except asyncio.CancelledError:
                cancelled = True
                raise
            return None
        if iface == "enp6s18":
            await asyncio.sleep(0.01)
            return {"serverId": "ABC123"}
        return None

    result = asyncio.run(
        network_bind.async_probe_interfaces(["enp6s19", "enp6s18"], probe)
    )
    assert result == ("enp6s18", {"serverId": "ABC123"})
    assert cancelled is True


def test_async_probe_ignores_fast_failure_and_uses_working_adapter():
    async def probe(iface: str | None):
        if iface == "enp6s19":
            raise OSError("Host is unreachable")
        if iface == "enp6s18":
            await asyncio.sleep(0.02)
            return {"serverId": "SOMFY1"}
        return None

    result = asyncio.run(
        network_bind.async_probe_interfaces(["enp6s19", "enp6s18"], probe)
    )
    assert result == ("enp6s18", {"serverId": "SOMFY1"})


def test_async_probe_supports_default_none_and_all_fail():
    async def all_fail(iface: str | None):
        if iface is None:
            return
        raise OSError("unreachable")

    assert asyncio.run(network_bind.async_probe_interfaces([], all_fail)) is None
    assert (
        asyncio.run(
            network_bind.async_probe_interfaces([None, "enp6s18", "enp6s19"], all_fail)
        )
        is None
    )

    async def default_wins(iface: str | None):
        if iface is None:
            return {"serverId": "DEF1"}
        await asyncio.sleep(0.05)
        return None

    assert asyncio.run(
        network_bind.async_probe_interfaces([None, "enp6s19"], default_wins)
    ) == (None, {"serverId": "DEF1"})
