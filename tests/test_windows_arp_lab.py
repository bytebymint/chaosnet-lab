from __future__ import annotations

import asyncio
import ipaddress
import queue
import threading
import time

import pytest
from pydantic import ValidationError

from chaosnet.backends.windows_arp_lab import (
    ARP_LAB_AUTHORIZATION,
    WindowsArpLabBackend,
    WindowsArpLabConfig,
)
from chaosnet.backends.windows_divert import CapturedPacket
from chaosnet.experiments.profiles import PRESET_PROFILES
from chaosnet.models.network import ChaosPolicy, ChaosScope


class FakeTransport:
    def __init__(self) -> None:
        self.incoming: queue.Queue[CapturedPacket] = queue.Queue()
        self.sent: list[CapturedPacket] = []
        self.stopping = threading.Event()
        self.closed = False

    def open(self, _packet_filter: str) -> None:
        return

    def receive(self) -> CapturedPacket | None:
        while not self.stopping.is_set():
            try:
                return self.incoming.get(timeout=0.02)
            except queue.Empty:
                pass
        return None

    def send(self, packet: CapturedPacket) -> None:
        self.sent.append(packet)

    def shutdown(self) -> None:
        self.stopping.set()

    def close(self) -> None:
        self.closed = True


def _config(**updates) -> WindowsArpLabConfig:
    values = {
        "enabled": True,
        "authorization_acknowledgement": ARP_LAB_AUTHORIZATION,
        "isolated_lab": True,
        "network_id": "isolated-lab",
        "upstream_interface": "Ethernet Lab",
        "downstream_interface": "Ethernet Lab",
        "downstream_subnets": ["192.168.50.0/24"],
        "redirector": {"ipv4": "192.168.50.2", "mac": "02:00:00:00:00:02"},
        "gateway": {"ipv4": "192.168.50.1", "mac": "02:00:00:00:00:01"},
        "victims": {"client": {"ipv4": "192.168.50.10", "mac": "02:00:00:00:00:10"}},
        "protected_addresses": ["192.168.50.2"],
        "state_database_path": r"C:\ProgramData\ChaosNet\arp.db",
    }
    values.update(updates)
    return WindowsArpLabConfig(**values)


def _packet(source: str, destination: str) -> CapturedPacket:
    payload = bytearray(60)
    payload[0] = 0x45
    payload[12:16] = ipaddress.ip_address(source).packed
    payload[16:20] = ipaddress.ip_address(destination).packed
    return CapturedPacket(bytes(payload), bytes(80))


def _wait(predicate, timeout=1.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.005)
    raise AssertionError("condition was not reached")


def test_arp_lab_configuration_is_tightly_bounded():
    assert _config().device_addresses == {"client": "192.168.50.10"}
    with pytest.raises(ValidationError, match="private IPv4"):
        _config(downstream_subnets=["8.8.8.0/24"])
    with pytest.raises(ValidationError, match="bounded between"):
        _config(downstream_subnets=["10.0.0.0/8"])
    with pytest.raises(ValidationError, match="protected management"):
        _config(protected_addresses=[])
    with pytest.raises(ValidationError, match="cannot be ARP lab victims"):
        _config(protected_addresses=["192.168.50.2", "192.168.50.10"])
    with pytest.raises(ValidationError, match="one explicitly named"):
        _config(downstream_interface="Other Adapter")
    with pytest.raises(ValidationError, match="at least one selected victim"):
        _config(victims={})
    with pytest.raises(ValidationError, match="unknown victim IDs"):
        _config(device_names={"unknown": "Not selected"})


def test_arp_lab_configuration_preserves_friendly_device_names():
    config = _config(device_names={"client": "  living-room-tv  "})
    assert config.device_names == {"client": "living-room-tv"}


def test_arp_lab_backend_uses_real_engine_and_restores_owned_state():
    async def scenario() -> None:
        transport = FakeTransport()
        states: list[str | None] = []
        backend = WindowsArpLabBackend(
            _config(),
            transport_factory=lambda: transport,
            state_store=states.append,
            validate_host=False,
        )
        policy = ChaosPolicy(
            experiment_id="CN-ARP001",
            scope=ChaosScope.ENTIRE_NETWORK,
            network_id="isolated-lab",
        )
        await backend.apply(PRESET_PROFILES["+100 ms Latency"], policy)
        assert states[-1] is not None
        transport.incoming.put(_packet("192.168.50.10", "1.1.1.1"))
        _wait(lambda: backend.stats().delayed_packets == 1)
        _wait(lambda: len(transport.sent) == 1)
        await backend.remove()
        assert states[-1] is None
        assert transport.closed

    asyncio.run(scenario())


def test_arp_lab_rejects_non_allowlisted_policy_ids():
    backend = WindowsArpLabBackend(_config(), validate_host=False)
    policy = ChaosPolicy(
        experiment_id="CN-ARP002",
        scope=ChaosScope.DEVICE,
        network_id="isolated-lab",
        target_ids=["unknown"],
    )
    with pytest.raises(Exception, match="non-allowlisted"):
        asyncio.run(backend.apply(PRESET_PROFILES["Packet Loss 5%"], policy))
