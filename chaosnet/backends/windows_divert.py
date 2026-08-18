from __future__ import annotations

import ctypes
import heapq
import ipaddress
import json
import os
import platform
import random
import re
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path, PureWindowsPath
from typing import Protocol

from pydantic import BaseModel, Field, field_validator, model_validator

from chaosnet.backends.base import BackendCapabilities, ChaosBackend
from chaosnet.backends.linux_tc import AUTHORIZATION_ACKNOWLEDGEMENT
from chaosnet.experiments.profiles import interpolate_profile
from chaosnet.models.experiment import ChaosProfile, Impairment
from chaosnet.models.network import ChaosPolicy, ChaosScope, DeploymentMode

_ALIAS_PATTERN = re.compile(r"^[^\x00\r\n]{1,128}$")
WINDIVERT_LAYER_NETWORK_FORWARD = 1
WINDIVERT_SHUTDOWN_RECV = 1
WINDIVERT_PARAM_QUEUE_LENGTH = 0
WINDIVERT_PARAM_QUEUE_TIME = 1
WINDIVERT_PARAM_QUEUE_SIZE = 2
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class WindowsDivertError(RuntimeError):
    """Base error for real Windows packet impairment."""


class WindowsDivertConfigurationError(WindowsDivertError):
    """Raised when the authorized forwarded path cannot be verified."""


class WindowsDivertApplyError(WindowsDivertError):
    """Raised when WinDivert activation fails and is rolled back."""


class WindowsDivertCleanupError(WindowsDivertError):
    """Raised when the owned worker/handle cannot be stopped and verified."""


class WindowsDivertConfig(BaseModel):
    enabled: bool = False
    authorization_acknowledgement: str = ""
    network_id: str = Field(min_length=1, max_length=80)
    mode: DeploymentMode = DeploymentMode.GATEWAY
    upstream_interface: str
    downstream_interface: str
    downstream_subnets: list[str] = Field(min_length=1)
    protected_addresses: list[str] = Field(default_factory=list)
    allow_unprotected_control_plane: bool = False
    device_addresses: dict[str, str] = Field(default_factory=dict)
    device_groups: dict[str, list[str]] = Field(default_factory=dict)
    windivert_dll_path: str
    state_database_path: str = r"C:\ProgramData\ChaosNet\chaosnet.db"
    queue_length: int = Field(default=8_192, ge=256, le=16_384)
    queue_size_bytes: int = Field(default=16 * 1024 * 1024, ge=65_535, le=32 * 1024 * 1024)
    queue_time_ms: int = Field(default=2_000, ge=100, le=16_000)
    max_delayed_packets: int = Field(default=4_096, ge=128, le=16_384)
    max_delayed_bytes: int = Field(default=16 * 1024 * 1024, ge=65_535, le=64 * 1024 * 1024)
    update_interval_seconds: float = Field(default=0.5, ge=0.2, le=10)

    @field_validator("upstream_interface", "downstream_interface")
    @classmethod
    def validate_alias(cls, value: str) -> str:
        if not _ALIAS_PATTERN.fullmatch(value):
            raise ValueError("interface alias contains unsupported characters")
        return value

    @field_validator("downstream_subnets")
    @classmethod
    def validate_subnets(cls, values: list[str]) -> list[str]:
        normalized: list[str] = []
        for value in values:
            network = ipaddress.ip_network(value, strict=False)
            if network.prefixlen == 0 or network.is_loopback or network.is_multicast:
                raise ValueError(f"unsafe downstream subnet: {value}")
            normalized.append(str(network))
        return normalized

    @field_validator("protected_addresses")
    @classmethod
    def validate_protected(cls, values: list[str]) -> list[str]:
        return [str(ipaddress.ip_address(value)) for value in values]

    @field_validator("device_addresses")
    @classmethod
    def validate_devices(cls, values: dict[str, str]) -> dict[str, str]:
        return {device_id: str(ipaddress.ip_address(value)) for device_id, value in values.items()}

    @field_validator("windivert_dll_path", "state_database_path")
    @classmethod
    def validate_absolute_windows_path(cls, value: str) -> str:
        if not PureWindowsPath(value).is_absolute() and not Path(value).is_absolute():
            raise ValueError("Windows backend paths must be absolute")
        return value

    @model_validator(mode="after")
    def validate_topology(self) -> WindowsDivertConfig:
        if self.mode not in {DeploymentMode.GATEWAY, DeploymentMode.BRIDGE}:
            raise ValueError(
                "Windows real mode supports gateway or verified forwarded bridge paths"
            )
        if self.upstream_interface.casefold() == self.downstream_interface.casefold():
            raise ValueError("upstream and downstream interfaces must be distinct")
        if not self.protected_addresses and not self.allow_unprotected_control_plane:
            raise ValueError(
                "protect a management address or explicitly allow an unprotected control plane"
            )
        networks = [ipaddress.ip_network(value) for value in self.downstream_subnets]
        for value in [*self.protected_addresses, *self.device_addresses.values()]:
            address = ipaddress.ip_address(value)
            if not any(address in network for network in networks):
                raise ValueError(f"address {value} is outside the authorized downstream subnets")
        unknown_group_devices = {
            device_id
            for members in self.device_groups.values()
            for device_id in members
            if device_id not in self.device_addresses
        }
        if unknown_group_devices:
            raise ValueError(
                "device_groups contain unknown device IDs: "
                + ", ".join(sorted(unknown_group_devices))
            )
        return self

    @classmethod
    def from_json_file(cls, path: Path | str) -> WindowsDivertConfig:
        return cls.model_validate_json(Path(path).read_text(encoding="utf-8"))


@dataclass(frozen=True, slots=True)
class CapturedPacket:
    payload: bytes
    address: bytes


class DivertTransport(Protocol):
    def open(self, packet_filter: str) -> None: ...

    def receive(self) -> CapturedPacket | None: ...

    def send(self, packet: CapturedPacket) -> None: ...

    def shutdown(self) -> None: ...

    def close(self) -> None: ...


class WinDivertTransport:
    """Minimal ctypes binding for the official signed WinDivert 2.2 API."""

    def __init__(self, config: WindowsDivertConfig) -> None:
        self.config = config
        self._dll = None
        self._handle = None

    def open(self, packet_filter: str) -> None:
        if platform.system() != "Windows":
            raise WindowsDivertConfigurationError("WinDivert is available only on Windows")
        dll_path = Path(self.config.windivert_dll_path)
        if not dll_path.is_file():
            raise WindowsDivertConfigurationError(f"WinDivert.dll not found: {dll_path}")
        driver_path = _required_driver_path(dll_path)
        if not driver_path.is_file():
            raise WindowsDivertConfigurationError(f"WinDivert driver not found: {driver_path}")
        self._dll = ctypes.WinDLL(str(dll_path), use_last_error=True)
        self._configure_functions()
        handle = self._dll.WinDivertOpen(
            packet_filter.encode("ascii"), WINDIVERT_LAYER_NETWORK_FORWARD, 0, 0
        )
        if handle in {None, INVALID_HANDLE_VALUE}:
            error = ctypes.get_last_error()
            raise WindowsDivertError(f"WinDivertOpen failed with Windows error {error}")
        self._handle = handle
        parameters = (
            (WINDIVERT_PARAM_QUEUE_LENGTH, self.config.queue_length),
            (WINDIVERT_PARAM_QUEUE_TIME, self.config.queue_time_ms),
            (WINDIVERT_PARAM_QUEUE_SIZE, self.config.queue_size_bytes),
        )
        for parameter, value in parameters:
            if not self._dll.WinDivertSetParam(self._handle, parameter, value):
                error = ctypes.get_last_error()
                self.close()
                raise WindowsDivertError(
                    f"WinDivertSetParam({parameter}) failed with Windows error {error}"
                )

    def receive(self) -> CapturedPacket | None:
        if self._dll is None or self._handle is None:
            return None
        packet_buffer = ctypes.create_string_buffer(65_535)
        address_buffer = ctypes.create_string_buffer(80)
        received = ctypes.c_uint32()
        success = self._dll.WinDivertRecv(
            self._handle,
            packet_buffer,
            len(packet_buffer),
            ctypes.byref(received),
            address_buffer,
        )
        if not success:
            error = ctypes.get_last_error()
            if error in {6, 232, 995}:  # closed, receive shutdown, or operation aborted
                return None
            raise WindowsDivertError(f"WinDivertRecv failed with Windows error {error}")
        return CapturedPacket(
            payload=packet_buffer.raw[: received.value], address=address_buffer.raw
        )

    def send(self, packet: CapturedPacket) -> None:
        if self._dll is None or self._handle is None:
            raise WindowsDivertError("WinDivert handle is closed")
        sent = ctypes.c_uint32()
        packet_buffer = ctypes.create_string_buffer(packet.payload)
        address_buffer = ctypes.create_string_buffer(packet.address, 80)
        if not self._dll.WinDivertSend(
            self._handle,
            packet_buffer,
            len(packet.payload),
            ctypes.byref(sent),
            address_buffer,
        ):
            error = ctypes.get_last_error()
            raise WindowsDivertError(f"WinDivertSend failed with Windows error {error}")
        if sent.value != len(packet.payload):
            raise WindowsDivertError("WinDivertSend reported a partial packet send")

    def shutdown(self) -> None:
        if self._dll is not None and self._handle is not None:
            # Stop capture while retaining send permission so the engine can
            # reinject packets that were already received into its bounded queue.
            self._dll.WinDivertShutdown(self._handle, WINDIVERT_SHUTDOWN_RECV)

    def close(self) -> None:
        if self._dll is not None and self._handle is not None:
            self._dll.WinDivertClose(self._handle)
        self._handle = None

    def _configure_functions(self) -> None:
        assert self._dll is not None
        self._dll.WinDivertOpen.argtypes = [
            ctypes.c_char_p,
            ctypes.c_int,
            ctypes.c_int16,
            ctypes.c_uint64,
        ]
        self._dll.WinDivertOpen.restype = ctypes.c_void_p
        self._dll.WinDivertRecv.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.c_void_p,
        ]
        self._dll.WinDivertRecv.restype = ctypes.c_int
        self._dll.WinDivertSend.argtypes = self._dll.WinDivertRecv.argtypes
        self._dll.WinDivertSend.restype = ctypes.c_int
        self._dll.WinDivertShutdown.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self._dll.WinDivertShutdown.restype = ctypes.c_int
        self._dll.WinDivertClose.argtypes = [ctypes.c_void_p]
        self._dll.WinDivertClose.restype = ctypes.c_int
        self._dll.WinDivertSetParam.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint64]
        self._dll.WinDivertSetParam.restype = ctypes.c_int


@dataclass(slots=True)
class DeviceEngineStats:
    packets: int = 0
    bytes: int = 0
    delayed_packets: int = 0
    dropped_packets: int = 0
    queue_overflow_drops: int = 0
    applied_delay_ms: float = 0.0


@dataclass(slots=True)
class WindowsEngineStats:
    captured_packets: int = 0
    captured_bytes: int = 0
    forwarded_packets: int = 0
    dropped_packets: int = 0
    delayed_packets: int = 0
    queue_packets: int = 0
    queue_bytes: int = 0
    send_failures: int = 0
    applied_delay_ms: float = 0.0
    last_error: str | None = None
    devices: dict[str, DeviceEngineStats] = field(default_factory=dict)


@dataclass(order=True, slots=True)
class _ScheduledPacket:
    release_at: float
    sequence: int
    packet: CapturedPacket = field(compare=False)
    device_id: str | None = field(compare=False)


class WindowsPacketEngine:
    def __init__(
        self,
        config: WindowsDivertConfig,
        policy: ChaosPolicy,
        impairment: Impairment,
        *,
        transport_factory: Callable[[], DivertTransport],
        seed: str,
        interface_indexes: set[int] | None = None,
    ) -> None:
        self.config = config
        self.policy = policy
        self.transport_factory = transport_factory
        self._impairment = impairment.model_copy(deep=True)
        self._rng = random.Random(seed)
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._started = threading.Event()
        self._thread: threading.Thread | None = None
        self._transport: DivertTransport | None = None
        self._queue: list[_ScheduledPacket] = []
        self._queue_bytes = 0
        self._sequence = 0
        self._next_send = {"upload": 0.0, "download": 0.0}
        self._stats = WindowsEngineStats(
            devices={device_id: DeviceEngineStats() for device_id in config.device_addresses}
        )
        self._networks = [ipaddress.ip_network(value) for value in config.downstream_subnets]
        self._address_to_device = {
            ipaddress.ip_address(value): device_id
            for device_id, value in config.device_addresses.items()
        }
        self._protected = {ipaddress.ip_address(value) for value in config.protected_addresses}
        self._excluded = self._resolve_ids(policy.excluded_target_ids, policy.excluded_addresses)
        self._targets = self._resolve_ids(policy.target_ids, policy.target_addresses)
        self._interface_indexes = interface_indexes

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive() and not self._stop.is_set())

    def start(self) -> None:
        if self._thread is not None:
            raise WindowsDivertError("packet engine was already started")
        self._thread = threading.Thread(target=self._run, name="ChaosNet-WinDivert", daemon=True)
        self._thread.start()
        if not self._started.wait(timeout=10):
            self.stop()
            raise WindowsDivertError("WinDivert worker did not start")
        with self._lock:
            if self._stats.last_error:
                error = self._stats.last_error
                self.stop()
                raise WindowsDivertError(error)

    def update(self, impairment: Impairment) -> None:
        with self._lock:
            self._impairment = impairment.model_copy(deep=True)

    def stop(self) -> None:
        self._stop.set()
        transport = self._transport
        if transport is not None:
            transport.shutdown()
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(timeout=10)
        if self._thread is not None and self._thread.is_alive():
            raise WindowsDivertCleanupError("WinDivert worker did not stop")

    def stats(self) -> WindowsEngineStats:
        with self._lock:
            devices = {
                key: DeviceEngineStats(**asdict(value))
                for key, value in self._stats.devices.items()
            }
            values = {key: value for key, value in asdict(self._stats).items() if key != "devices"}
            return WindowsEngineStats(**values, devices=devices)

    def _run(self) -> None:
        try:
            self._transport = self.transport_factory()
            self._transport.open(
                _build_forward_filter(self.config.downstream_subnets, self._interface_indexes)
            )
            self._started.set()
            receiver = threading.Thread(
                target=self._receive_loop, name="ChaosNet-WinDivert-Receive", daemon=True
            )
            receiver.start()
            while not self._stop.is_set():
                self._release_due_packets()
                self._stop.wait(0.002)
            self._transport.shutdown()
            receiver.join(timeout=5)
            self._flush_queue()
        except Exception as error:
            with self._lock:
                self._stats.last_error = str(error)
            self._stop.set()
            self._started.set()
        finally:
            if self._transport is not None:
                self._transport.close()

    def _receive_loop(self) -> None:
        assert self._transport is not None
        try:
            while not self._stop.is_set():
                packet = self._transport.receive()
                if packet is None:
                    if not self._stop.is_set():
                        with self._lock:
                            self._stats.last_error = "packet transport stopped unexpectedly"
                        self._stop.set()
                    break
                self._handle_packet(packet)
        except Exception as error:
            with self._lock:
                self._stats.last_error = str(error)
            self._stop.set()

    def _handle_packet(self, packet: CapturedPacket) -> None:
        parsed = _parse_packet_addresses(packet.payload)
        if parsed is None:
            self._send_immediately(packet)
            return
        source, destination = parsed
        device_address = source if self._in_downstream(source) else destination
        direction = "upload" if self._in_downstream(source) else "download"
        device_id = self._address_to_device.get(device_address)
        with self._lock:
            self._stats.captured_packets += 1
            self._stats.captured_bytes += len(packet.payload)
            if device_id:
                device_stats = self._stats.devices[device_id]
                device_stats.packets += 1
                device_stats.bytes += len(packet.payload)
            if not self._should_impair(device_address):
                self._send_locked(packet)
                return
            impairment = self._impairment.model_copy(deep=True)
            if (
                impairment.blackout
                or (impairment.dns_failure and _is_dns_packet(packet.payload))
                or (impairment.mtu_bytes is not None and len(packet.payload) > impairment.mtu_bytes)
                or self._rng.random() * 100 < impairment.loss_percent
            ):
                self._record_drop(device_id, overflow=False)
                return
            delay_ms = max(0.0, impairment.latency_ms)
            if impairment.jitter_ms:
                delay_ms = max(0.0, delay_ms + self._rng.uniform(-1, 1) * impairment.jitter_ms)
            now = time.monotonic()
            release_at = now + delay_ms / 1000
            if impairment.bandwidth_mbps:
                transmission = len(packet.payload) * 8 / (impairment.bandwidth_mbps * 1_000_000)
                release_at = max(release_at, self._next_send[direction])
                self._next_send[direction] = release_at + transmission
            if delay_ms <= 0 and not impairment.bandwidth_mbps:
                self._send_locked(packet)
                return
            if (
                len(self._queue) >= self.config.max_delayed_packets
                or self._queue_bytes + len(packet.payload) > self.config.max_delayed_bytes
            ):
                self._record_drop(device_id, overflow=True)
                return
            self._sequence += 1
            heapq.heappush(
                self._queue,
                _ScheduledPacket(release_at, self._sequence, packet, device_id),
            )
            self._queue_bytes += len(packet.payload)
            self._stats.delayed_packets += 1
            self._stats.applied_delay_ms += max(0.0, (release_at - now) * 1000)
            if device_id:
                device_stats.delayed_packets += 1
                device_stats.applied_delay_ms += max(0.0, (release_at - now) * 1000)
            self._sync_queue_stats()

    def _release_due_packets(self) -> None:
        with self._lock:
            now = time.monotonic()
            while self._queue and self._queue[0].release_at <= now:
                scheduled = heapq.heappop(self._queue)
                self._queue_bytes -= len(scheduled.packet.payload)
                self._send_locked(scheduled.packet)
            self._sync_queue_stats()

    def _flush_queue(self) -> None:
        with self._lock:
            while self._queue:
                scheduled = heapq.heappop(self._queue)
                self._queue_bytes -= len(scheduled.packet.payload)
                self._send_locked(scheduled.packet)
            self._sync_queue_stats()

    def _send_immediately(self, packet: CapturedPacket) -> None:
        with self._lock:
            self._send_locked(packet)

    def _send_locked(self, packet: CapturedPacket) -> None:
        assert self._transport is not None
        try:
            self._transport.send(packet)
            self._stats.forwarded_packets += 1
        except Exception as error:
            self._stats.send_failures += 1
            self._stats.last_error = str(error)
            self._stop.set()

    def _record_drop(self, device_id: str | None, *, overflow: bool) -> None:
        self._stats.dropped_packets += 1
        if device_id:
            device_stats = self._stats.devices[device_id]
            device_stats.dropped_packets += 1
            if overflow:
                device_stats.queue_overflow_drops += 1

    def _sync_queue_stats(self) -> None:
        self._stats.queue_packets = len(self._queue)
        self._stats.queue_bytes = self._queue_bytes

    def _should_impair(self, address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
        if address in self._protected or address in self._excluded:
            return False
        if self.policy.scope is ChaosScope.ENTIRE_NETWORK:
            return True
        return address in self._targets

    def _in_downstream(self, address) -> bool:
        return any(address in network for network in self._networks)

    def _resolve_ids(self, ids: list[str], explicit: list[str]) -> set:
        addresses = {ipaddress.ip_address(value) for value in explicit}
        for device_id in ids:
            value = self.config.device_addresses.get(device_id)
            if value:
                addresses.add(ipaddress.ip_address(value))
        return addresses


class WindowsDivertOwnedState(BaseModel):
    state_type: str = "windows_divert"
    experiment_id: str
    scope: ChaosScope
    backend: str = "Windows WinDivert"
    network_id: str
    mode: DeploymentMode
    process_id: int


class WindowsDivertBackend(ChaosBackend):
    name = "Windows WinDivert"

    def __init__(
        self,
        config: WindowsDivertConfig,
        *,
        transport_factory: Callable[[], DivertTransport] | None = None,
        state_store: Callable[[str | None], None] | None = None,
        validate_host: bool = True,
    ) -> None:
        self.config = config
        self.transport_factory = transport_factory or (lambda: WinDivertTransport(config))
        self.state_store = state_store
        self.validate_host = validate_host
        self.engine: WindowsPacketEngine | None = None
        self.active_state: WindowsDivertOwnedState | None = None
        self.policy: ChaosPolicy | None = None
        self._last_update_bucket: int | None = None
        self._interface_indexes: set[int] | None = None

    async def capabilities(self) -> BackendCapabilities:
        available = self.config.enabled and self._authorization_valid()
        return BackendCapabilities(
            latency=available,
            loss=available,
            jitter=available,
            bandwidth=available,
            blackout=available,
            dns_failure=available,
            mtu=available,
            device_scope=available and bool(self.config.device_addresses),
            group_scope=available and bool(self.config.device_addresses),
            network_scope=available,
            exclusions=available,
            gateway_mode=available and self.config.mode is DeploymentMode.GATEWAY,
            bridge_mode=available and self.config.mode is DeploymentMode.BRIDGE,
        )

    def validate_ready(self) -> None:
        if not self.config.enabled:
            raise WindowsDivertConfigurationError("Windows real backend is disabled")
        if not self._authorization_valid():
            raise WindowsDivertConfigurationError("authorization acknowledgement is missing")
        if not self.validate_host:
            return
        if platform.system() != "Windows":
            raise WindowsDivertConfigurationError("WinDivert is available only on Windows")
        if not ctypes.windll.shell32.IsUserAnAdmin():
            raise WindowsDivertConfigurationError("Administrator privileges are required")
        if not Path(self.config.windivert_dll_path).is_file():
            raise WindowsDivertConfigurationError("the configured WinDivert.dll does not exist")
        if not _required_driver_path(Path(self.config.windivert_dll_path)).is_file():
            raise WindowsDivertConfigurationError(
                "the architecture-matched WinDivert driver is not beside the DLL"
            )
        self._interface_indexes = self._validate_windows_topology()

    async def apply(self, profile: ChaosProfile, policy: ChaosPolicy | None = None) -> None:
        if policy is None or not policy.experiment_id:
            raise WindowsDivertConfigurationError(
                "real Windows impairment requires an experiment-owned policy"
            )
        if self.engine is not None:
            raise WindowsDivertConfigurationError("a Windows impairment is already active")
        self._validate_policy(policy)
        self.validate_ready()
        state = WindowsDivertOwnedState(
            experiment_id=policy.experiment_id,
            scope=policy.scope,
            network_id=self.config.network_id,
            mode=self.config.mode,
            process_id=os.getpid(),
        )
        self.active_state = state
        self._persist_state()
        engine = WindowsPacketEngine(
            self.config,
            policy,
            interpolate_profile(profile, 0),
            transport_factory=self.transport_factory,
            seed=policy.experiment_id,
            interface_indexes=self._interface_indexes,
        )
        try:
            engine.start()
        except Exception as error:
            self.active_state = None
            self._persist_state()
            raise WindowsDivertApplyError(f"WinDivert activation rolled back: {error}") from error
        self.engine = engine
        self.policy = policy.model_copy(deep=True)
        self._last_update_bucket = None

    async def update(self, profile: ChaosProfile, elapsed_seconds: float) -> None:
        if self.engine is None:
            raise WindowsDivertError("no active Windows impairment")
        bucket = int(elapsed_seconds / self.config.update_interval_seconds)
        if bucket == self._last_update_bucket:
            return
        self.engine.update(interpolate_profile(profile, elapsed_seconds))
        self._last_update_bucket = bucket

    async def remove(self) -> None:
        if self.engine is None:
            self.active_state = None
            self._persist_state()
            return
        try:
            self.engine.stop()
        except Exception as error:
            self._persist_state()
            raise WindowsDivertCleanupError(str(error)) from error
        self.engine = None
        self.policy = None
        self._last_update_bucket = None
        self.active_state = None
        self._persist_state()

    async def verify_removed(self) -> bool:
        return self.engine is None or not self.engine.running

    def stats(self) -> WindowsEngineStats:
        return self.engine.stats() if self.engine else WindowsEngineStats()

    def _authorization_valid(self) -> bool:
        return self.config.authorization_acknowledgement == AUTHORIZATION_ACKNOWLEDGEMENT

    def _validate_policy(self, policy: ChaosPolicy) -> None:
        if policy.scope is ChaosScope.LOCAL_HOST:
            raise WindowsDivertConfigurationError(
                "forwarded gateway/bridge mode cannot target local-host scope"
            )
        if policy.network_id and policy.network_id != self.config.network_id:
            raise WindowsDivertConfigurationError("policy network does not match configuration")
        target = self._resolve_policy_addresses(policy.target_ids, policy.target_addresses)
        excluded = self._resolve_policy_addresses(
            policy.excluded_target_ids, policy.excluded_addresses
        )
        networks = [ipaddress.ip_network(value) for value in self.config.downstream_subnets]
        for address in target | excluded:
            if not any(address in network for network in networks):
                raise WindowsDivertConfigurationError(
                    f"policy address is outside authorized downstream subnets: {address}"
                )
        if policy.scope in {ChaosScope.DEVICE, ChaosScope.DEVICE_GROUP} and not target:
            raise WindowsDivertConfigurationError("device/group scope requires mapped targets")
        if target & excluded:
            raise WindowsDivertConfigurationError("target addresses cannot also be excluded")

    def _resolve_policy_addresses(self, ids: list[str], explicit: list[str]) -> set:
        resolved = {ipaddress.ip_address(value) for value in explicit}
        for device_id in ids:
            value = self.config.device_addresses.get(device_id)
            if value:
                resolved.add(ipaddress.ip_address(value))
        return resolved

    def _validate_windows_topology(self) -> set[int]:
        aliases = [self.config.upstream_interface, self.config.downstream_interface]
        quoted = ",".join("'" + alias.replace("'", "''") + "'" for alias in aliases)
        if self.config.mode is DeploymentMode.GATEWAY:
            address_families = sorted(
                {
                    "IPv4" if ipaddress.ip_network(value).version == 4 else "IPv6"
                    for value in self.config.downstream_subnets
                }
            )
            quoted_families = ",".join(f"'{family}'" for family in address_families)
            script = (
                f"Get-NetIPInterface -InterfaceAlias @({quoted}) "
                f"-AddressFamily @({quoted_families}) | "
                "Select-Object InterfaceAlias,InterfaceIndex,"
                "@{Name='AddressFamily';Expression={$_.AddressFamily.ToString()}},"
                "@{Name='ConnectionState';Expression={$_.ConnectionState.ToString()}},"
                "@{Name='Forwarding';Expression={$_.Forwarding.ToString()}} | "
                "ConvertTo-Json -Compress"
            )
        else:
            script = (
                f"Get-NetAdapter -Name @({quoted}) | "
                "Select-Object @{Name='InterfaceAlias';Expression={$_.Name}},"
                "@{Name='InterfaceIndex';Expression={$_.ifIndex}},"
                "@{Name='ConnectionState';Expression={if ($_.Status -eq 'Up') {'Connected'} else {$_.Status}}},"
                "@{Name='Forwarding';Expression={'Enabled'}} | ConvertTo-Json -Compress"
            )
        completed = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                script,
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
            shell=False,
        )
        if completed.returncode != 0:
            raise WindowsDivertConfigurationError(
                completed.stderr.strip() or "failed to inspect Windows forwarding interfaces"
            )
        rows = json.loads(completed.stdout or "[]")
        if isinstance(rows, dict):
            rows = [rows]
        indexes: set[int] = set()
        if self.config.mode is DeploymentMode.GATEWAY:
            by_key = {
                (
                    str(row.get("InterfaceAlias", "")).casefold(),
                    str(row.get("AddressFamily", "")),
                ): row
                for row in rows
            }
            required_rows = [
                (alias, family, by_key.get((alias.casefold(), family)))
                for alias in aliases
                for family in address_families
            ]
        else:
            by_alias = {str(row.get("InterfaceAlias", "")).casefold(): row for row in rows}
            required_rows = [(alias, "bridge", by_alias.get(alias.casefold())) for alias in aliases]
        for alias, family, row in required_rows:
            if not row or row.get("ConnectionState") != "Connected":
                raise WindowsDivertConfigurationError(
                    f"interface is not connected for {family}: {alias}"
                )
            if row.get("Forwarding") != "Enabled":
                raise WindowsDivertConfigurationError(
                    f"IP forwarding is not preconfigured for {family}: {alias}"
                )
            try:
                indexes.add(int(row["InterfaceIndex"]))
            except (KeyError, TypeError, ValueError) as error:
                raise WindowsDivertConfigurationError(
                    f"could not resolve interface index: {alias}"
                ) from error
        return indexes

    def _persist_state(self) -> None:
        if self.state_store:
            self.state_store(self.active_state.model_dump_json() if self.active_state else None)


def _build_forward_filter(subnets: list[str], interface_indexes: set[int] | None = None) -> str:
    ipv4: list[str] = []
    ipv6: list[str] = []
    for value in subnets:
        network = ipaddress.ip_network(value)
        terms = f"(ip.SrcAddr == {network} or ip.DstAddr == {network})"
        (ipv4 if network.version == 4 else ipv6).append(terms)
    families: list[str] = []
    if ipv4:
        families.append("(ip and (" + " or ".join(ipv4) + "))")
    if ipv6:
        families.append("(ipv6 and (" + " or ".join(ipv6) + "))")
    subnet_filter = " or ".join(families)
    if not interface_indexes:
        return subnet_filter
    interface_filter = " or ".join(f"ifIdx == {value}" for value in sorted(interface_indexes))
    return f"({interface_filter}) and ({subnet_filter})"


def _parse_packet_addresses(payload: bytes):
    if not payload:
        return None
    version = payload[0] >> 4
    if version == 4 and len(payload) >= 20:
        return ipaddress.ip_address(payload[12:16]), ipaddress.ip_address(payload[16:20])
    if version == 6 and len(payload) >= 40:
        return ipaddress.ip_address(payload[8:24]), ipaddress.ip_address(payload[24:40])
    return None


def _is_dns_packet(payload: bytes) -> bool:
    if not payload:
        return False
    version = payload[0] >> 4
    if version == 4 and len(payload) >= 20:
        header_length = (payload[0] & 0x0F) * 4
        protocol = payload[9]
        transport_offset = header_length
    elif version == 6 and len(payload) >= 40:
        protocol = payload[6]
        transport_offset = 40
    else:
        return False
    if protocol not in {6, 17} or len(payload) < transport_offset + 4:
        return False
    source_port = int.from_bytes(payload[transport_offset : transport_offset + 2], "big")
    destination_port = int.from_bytes(payload[transport_offset + 2 : transport_offset + 4], "big")
    return source_port in {53, 853} or destination_port in {53, 853}


def _required_driver_path(dll_path: Path) -> Path:
    driver = "WinDivert64.sys" if ctypes.sizeof(ctypes.c_void_p) == 8 else "WinDivert32.sys"
    return dll_path.with_name(driver)
