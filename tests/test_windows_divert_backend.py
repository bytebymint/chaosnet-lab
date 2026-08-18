import asyncio
import ipaddress
import queue
import threading
import time

import pytest
from pydantic import ValidationError

from chaosnet.backends.linux_tc import AUTHORIZATION_ACKNOWLEDGEMENT
from chaosnet.backends.windows_divert import (
    CapturedPacket,
    WindowsDivertApplyError,
    WindowsDivertBackend,
    WindowsDivertConfig,
    WindowsPacketEngine,
    _build_forward_filter,
    _parse_packet_addresses,
)
from chaosnet.experiments.profiles import PRESET_PROFILES
from chaosnet.models.experiment import Impairment
from chaosnet.models.network import ChaosPolicy, ChaosScope, DeploymentMode
from chaosnet.ui.windows_bridge import WindowsLabController


class FakeDivertTransport:
    def __init__(self, *, open_error: str | None = None) -> None:
        self.open_error = open_error
        self.packet_filter = ""
        self.incoming: queue.Queue[CapturedPacket] = queue.Queue()
        self.sent: list[CapturedPacket] = []
        self.shutdown_requested = threading.Event()
        self.closed = False
        self._lock = threading.Lock()

    def open(self, packet_filter: str) -> None:
        if self.open_error:
            raise RuntimeError(self.open_error)
        self.packet_filter = packet_filter

    def receive(self) -> CapturedPacket | None:
        while not self.shutdown_requested.is_set():
            try:
                return self.incoming.get(timeout=0.02)
            except queue.Empty:
                continue
        return None

    def send(self, packet: CapturedPacket) -> None:
        with self._lock:
            self.sent.append(packet)

    def shutdown(self) -> None:
        self.shutdown_requested.set()

    def close(self) -> None:
        self.closed = True


def _config(**updates) -> WindowsDivertConfig:
    values = {
        "enabled": True,
        "authorization_acknowledgement": AUTHORIZATION_ACKNOWLEDGEMENT,
        "network_id": "windows-lab",
        "mode": DeploymentMode.GATEWAY,
        "upstream_interface": "Ethernet WAN",
        "downstream_interface": "Ethernet LAN",
        "downstream_subnets": ["192.0.2.0/24"],
        "protected_addresses": ["192.0.2.2"],
        "device_addresses": {"phone": "192.0.2.10", "camera": "192.0.2.11"},
        "windivert_dll_path": r"C:\ChaosNet\WinDivert.dll",
        "state_database_path": r"C:\ProgramData\ChaosNet\chaosnet.db",
    }
    values.update(updates)
    return WindowsDivertConfig(**values)


def _policy(scope=ChaosScope.ENTIRE_NETWORK) -> ChaosPolicy:
    return ChaosPolicy(
        experiment_id="CN-WIN001",
        scope=scope,
        network_id="windows-lab",
        target_ids=[] if scope is ChaosScope.ENTIRE_NETWORK else ["phone"],
    )


def _ipv4(source: str, destination: str, size: int = 60) -> CapturedPacket:
    payload = bytearray(max(20, size))
    payload[0] = 0x45
    payload[8] = 64
    payload[9] = 6
    payload[12:16] = ipaddress.ip_address(source).packed
    payload[16:20] = ipaddress.ip_address(destination).packed
    return CapturedPacket(bytes(payload), bytes(80))


def _wait_for(predicate, timeout=1.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.005)
    raise AssertionError("condition was not reached before timeout")


def test_windows_config_fails_closed_and_supports_gateway_or_bridge():
    with pytest.raises(ValidationError, match="protect a management address"):
        _config(protected_addresses=[])
    with pytest.raises(ValidationError, match="unsafe downstream subnet"):
        _config(downstream_subnets=["0.0.0.0/0"])
    with pytest.raises(ValidationError, match="outside the authorized downstream"):
        _config(device_addresses={"phone": "198.51.100.10"})
    assert _config(mode=DeploymentMode.BRIDGE).mode is DeploymentMode.BRIDGE


def test_forward_filter_and_packet_parsing_are_subnet_bounded():
    packet = _ipv4("192.0.2.10", "203.0.113.5")
    source, destination = _parse_packet_addresses(packet.payload)
    assert str(source) == "192.0.2.10"
    assert str(destination) == "203.0.113.5"
    packet_filter = _build_forward_filter(["192.0.2.0/24", "2001:db8::/64"])
    assert "ip.SrcAddr == 192.0.2.0/24" in packet_filter
    assert "ipv6" in packet_filter
    bounded_filter = _build_forward_filter(["192.0.2.0/24"], {12, 7})
    assert bounded_filter.startswith("(ifIdx == 7 or ifIdx == 12) and")


def test_engine_delays_target_traffic_but_bypasses_protected_address():
    transport = FakeDivertTransport()
    engine = WindowsPacketEngine(
        _config(),
        _policy(),
        Impairment(latency_ms=30),
        transport_factory=lambda: transport,
        seed="CN-WIN001",
    )
    engine.start()
    protected = _ipv4("192.0.2.2", "203.0.113.5")
    phone = _ipv4("192.0.2.10", "203.0.113.5")
    transport.incoming.put(protected)
    transport.incoming.put(phone)

    _wait_for(lambda: len(transport.sent) >= 1)
    assert transport.sent[0] == protected
    _wait_for(lambda: len(transport.sent) == 2)
    stats = engine.stats()
    assert stats.captured_packets == 2
    assert stats.delayed_packets == 1
    assert stats.devices["phone"].delayed_packets == 1
    engine.stop()
    assert transport.closed


def test_device_scope_bypasses_other_devices_and_blackout_drops_target():
    transport = FakeDivertTransport()
    engine = WindowsPacketEngine(
        _config(),
        _policy(ChaosScope.DEVICE),
        Impairment(blackout=True),
        transport_factory=lambda: transport,
        seed="CN-WIN002",
    )
    engine.start()
    phone = _ipv4("192.0.2.10", "203.0.113.5")
    camera = _ipv4("192.0.2.11", "203.0.113.5")
    transport.incoming.put(phone)
    transport.incoming.put(camera)

    _wait_for(lambda: engine.stats().captured_packets == 2)
    _wait_for(lambda: len(transport.sent) == 1)
    assert transport.sent == [camera]
    assert engine.stats().devices["phone"].dropped_packets == 1
    engine.stop()


def test_windows_backend_apply_update_remove_and_state_ownership():
    async def scenario():
        transport = FakeDivertTransport()
        stored: list[str | None] = []
        backend = WindowsDivertBackend(
            _config(),
            transport_factory=lambda: transport,
            state_store=stored.append,
            validate_host=False,
        )
        profile = PRESET_PROFILES["Intermittent"]
        await backend.apply(profile, _policy())
        assert backend.active_state is not None
        assert stored[-1] is not None

        await backend.update(profile, 16)
        transport.incoming.put(_ipv4("192.0.2.10", "203.0.113.5"))
        _wait_for(lambda: backend.stats().dropped_packets == 1)
        await backend.remove()

        assert stored[-1] is None
        assert await backend.verify_removed()
        assert transport.closed

    asyncio.run(scenario())


def test_windows_backend_rolls_back_metadata_when_driver_open_fails():
    async def scenario():
        transport = FakeDivertTransport(open_error="driver unavailable")
        stored: list[str | None] = []
        backend = WindowsDivertBackend(
            _config(),
            transport_factory=lambda: transport,
            state_store=stored.append,
            validate_host=False,
        )
        with pytest.raises(WindowsDivertApplyError, match="rolled back"):
            await backend.apply(PRESET_PROFILES["Bad Wi-Fi"], _policy())
        assert stored[-1] is None
        assert transport.closed

    asyncio.run(scenario())


def test_windows_desktop_requires_real_forwarded_packets_before_ready():
    transport = FakeDivertTransport()
    backend = WindowsDivertBackend(
        _config(), transport_factory=lambda: transport, validate_host=False
    )
    controller = WindowsLabController(
        _config(), backend=backend, probe_function=lambda _address: True, database_path=":memory:"
    )
    controller.setBaselineDuration(5)
    controller.beginBaseline()
    transport.incoming.put(_ipv4("192.0.2.10", "203.0.113.5"))
    _wait_for(lambda: backend.stats().captured_packets == 1)
    for _ in range(25):
        controller._tick()
    assert controller.state == "READY"
    assert not controller.isDemoMode
    assert controller.dataModeLabel == "REAL ENGINE DATA"
    controller.shutdown()


def test_windows_desktop_runs_real_impairment_cleanup_and_recovery():
    transport = FakeDivertTransport()
    backend = WindowsDivertBackend(
        _config(), transport_factory=lambda: transport, validate_host=False
    )
    controller = WindowsLabController(
        _config(), backend=backend, probe_function=lambda _address: True, database_path=":memory:"
    )
    controller.setBaselineDuration(5)
    controller.beginBaseline()
    transport.incoming.put(_ipv4("192.0.2.10", "203.0.113.5"))
    _wait_for(lambda: backend.stats().captured_packets == 1)
    for _ in range(25):
        controller._tick()
    controller.selectProfile("+100 ms Latency")
    controller.startChaos()
    transport.incoming.put(_ipv4("192.0.2.10", "203.0.113.5"))
    _wait_for(lambda: backend.stats().delayed_packets == 1)
    controller.stopAndRecover()
    for _ in range(20):
        controller._tick()
        if controller.state == "COMPLETE":
            break
        time.sleep(0.005)

    assert controller.state == "COMPLETE"
    assert backend.engine is None
    assert controller.historyItems[0]["demo"] is False
    controller.shutdown()
