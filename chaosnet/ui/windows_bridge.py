from __future__ import annotations

import asyncio
import ctypes
import ipaddress
import os
import subprocess
import sys
import tempfile
import threading
import urllib.request
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import Property, QCoreApplication, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

from chaosnet.backends.windows_arp_lab import (
    ARP_LAB_AUTHORIZATION,
    ArpLabPeer,
    WindowsArpLabBackend,
    WindowsArpLabConfig,
)
from chaosnet.backends.windows_divert import (
    DeviceEngineStats,
    WindowsDivertBackend,
    WindowsDivertConfig,
    WindowsEngineStats,
)
from chaosnet.backends.windows_inventory import (
    WindowsNetworkInventory,
    discover_windows_network,
    windows_prerequisites,
)
from chaosnet.core.events import EventCategory
from chaosnet.core.state import ExperimentState
from chaosnet.experiments.baseline import calculate_baseline
from chaosnet.experiments.network import calculate_device_health, calculate_device_recovery_score
from chaosnet.experiments.profiles import PRESET_PROFILES, interpolate_profile
from chaosnet.experiments.recovery import calculate_recovery_score
from chaosnet.models.experiment import (
    ChaosProfile,
    ExperimentRecord,
    Impairment,
    MetricSnapshot,
    ProfilePoint,
)
from chaosnet.models.network import (
    ChaosPolicy,
    ChaosScope,
    DeviceExperimentResult,
    DeviceGroup,
    DeviceMetric,
    DeviceRecoveryState,
    NetworkDevice,
    NetworkStateSnapshot,
)
from chaosnet.storage.database import data_directory
from chaosnet.ui.bridge import DemoLabController

_PASS_THROUGH_PROFILE = ChaosProfile(
    name="Windows pass-through baseline",
    description="Zero-impairment forwarded-packet observation.",
    duration_seconds=86_400,
    points=[ProfilePoint(at_seconds=0, impairment=Impairment())],
)

_NPCAP_VERSION = "1.88"
_NPCAP_DOWNLOAD_PAGE = "https://npcap.com/#download"
_NPCAP_INSTALLER_URL = f"https://npcap.com/dist/npcap-{_NPCAP_VERSION}.exe"
_MAX_NPCAP_INSTALLER_BYTES = 8 * 1024 * 1024


class WindowsLabController(DemoLabController):
    """Desktop controller backed by real WinDivert forwarded-packet telemetry."""

    def __init__(
        self,
        config: WindowsDivertConfig | WindowsArpLabConfig | None = None,
        *,
        backend: WindowsDivertBackend | WindowsArpLabBackend | None = None,
        probe_function=None,
        database_path: Path | str | None = None,
        inventory_provider=discover_windows_network,
        prerequisite_provider=windows_prerequisites,
    ) -> None:
        setup_required = config is None
        inventory = inventory_provider() if setup_required else _empty_inventory()
        if config is None:
            config = _draft_arp_config(inventory)
        state_path = Path(database_path or config.state_database_path)
        if str(state_path) != ":memory:":
            state_path.parent.mkdir(parents=True, exist_ok=True)
        super().__init__(database_path=state_path)
        self._config = config
        if backend is not None:
            self._backend = backend
        elif isinstance(config, WindowsArpLabConfig):
            self._backend = WindowsArpLabBackend(
                config, state_store=self._repository.set_active_state
            )
        else:
            self._backend = WindowsDivertBackend(
                config, state_store=self._repository.set_active_state
            )
        self._probe_function = probe_function or _ping_address
        self._devices = [
            NetworkDevice(
                id=device_id,
                ip=address,
                mac=(
                    config.victims[device_id].mac
                    if isinstance(config, WindowsArpLabConfig)
                    else None
                ),
                detected_name=(
                    config.device_names.get(device_id) or _fallback_device_name(address)
                    if isinstance(config, WindowsArpLabConfig)
                    else None
                ),
                user_label=(
                    None
                    if isinstance(config, WindowsArpLabConfig)
                    else device_id.replace("-", " ").title()
                ),
                online=isinstance(config, WindowsArpLabConfig),
                metric=DeviceMetric(),
                health_score=None,
            )
            for device_id, address in config.device_addresses.items()
        ]
        labels = self._repository.device_labels()
        for device in self._devices:
            device.user_label = labels.get(device.id) or device.user_label
        configured_groups = [
            DeviceGroup(
                id=f"configured-{index}",
                name=name,
                device_ids=list(device_ids),
            )
            for index, (name, device_ids) in enumerate(config.device_groups.items(), start=1)
        ]
        valid_device_ids = {device.id for device in self._devices}
        saved_groups = self._repository.list_device_groups()
        valid_saved_groups = [
            group
            for group in saved_groups
            if (group.id.startswith("configured-") or group.id.startswith("group-"))
            and set(group.device_ids) <= valid_device_ids
        ]
        for group in saved_groups:
            if group not in valid_saved_groups:
                self._repository.delete_device_group(group.id)
        if valid_saved_groups:
            self._groups = valid_saved_groups
        else:
            self._groups = configured_groups
            for group in self._groups:
                self._repository.save_device_group(group)
        self._selected_device_id = self._devices[0].id if self._devices else ""
        self._selected_group_id = self._groups[0].id if self._groups else ""
        protected = set(config.protected_addresses)
        self._protected_device_ids = {
            device.id for device in self._devices if device.ip in protected
        }
        self._excluded_device_ids = set(self._protected_device_ids)
        self._device_baselines = {device.id: DeviceMetric() for device in self._devices}
        self._device_peaks = {}
        self._current = MetricSnapshot(elapsed_seconds=0)
        self._network_health = 0
        self._baseline_network_health = 0
        self._last_engine_stats = WindowsEngineStats(
            devices={device.id: DeviceEngineStats() for device in self._devices}
        )
        self._last_device_stats = {device.id: DeviceEngineStats() for device in self._devices}
        self._real_experiment_id = ""
        self._executor = ThreadPoolExecutor(
            max_workers=max(1, min(16, len(self._devices))),
            thread_name_prefix="ChaosNet-Recovery-Probe",
        )
        self._probe_futures: dict[str, Future] = {}
        self._probe_started_at: dict[str, float] = {}
        self._recovered_at: dict[str, float] = {}
        self._last_probe_retry = 0.0
        self._setup_required = setup_required
        self._setup_state_path = state_path
        self.setup_controller = (
            WindowsSetupController(
                self,
                inventory,
                inventory_provider=inventory_provider,
                prerequisite_provider=prerequisite_provider,
            )
            if setup_required
            else None
        )
        path_name = "isolated ARP relay" if self.isArpLabMode else "WinDivert forwarded path"
        self._status_message = (
            f"Windows real {path_name} configured for {config.network_id}. "
            "Baseline must observe relayed packets before chaos can start."
        )
        self._events.clear()
        self._add_event(
            EventCategory.SYSTEM,
            f"Windows {path_name} configured; no packet interception is active until baseline",
        )
        if setup_required:
            self._page = "setup"
            self._status_message = (
                "An unfinished Windows relay session needs recovery before a new lab can start."
                if self._repository.active_state()
                else inventory.message
            )
            self._events.clear()
            self._add_event(
                EventCategory.SYSTEM,
                "Windows lab setup opened; no packet interception or ARP redirection is active",
            )

    @Property(bool, constant=True)
    def isDemoMode(self) -> bool:
        return False

    @Property(bool, constant=True)
    def isArpLabMode(self) -> bool:
        return isinstance(self._config, WindowsArpLabConfig)

    @Property(str, constant=True)
    def backendName(self) -> str:
        return self._backend.name

    @Property(str, constant=True)
    def dataModeLabel(self) -> str:
        return "REAL ENGINE DATA"

    @Property(float, notify=DemoLabController.changed)
    def baselineLatency(self) -> float:
        if self._baseline and self._baseline.latency_ms is not None:
            return self._baseline.latency_ms
        return 0

    @Property(str, constant=True)
    def backendSafetyLabel(self) -> str:
        if isinstance(self._config, WindowsArpLabConfig):
            return "Allowlist-only isolated ARP relay"
        return "Administrator-gated forwarded path"

    @Property(str, constant=True)
    def networkName(self) -> str:
        return self._config.network_id

    @Property(str, constant=True)
    def deploymentMode(self) -> str:
        if isinstance(self._config, WindowsArpLabConfig):
            return "Isolated ARP Lab (Windows)"
        return f"{self._config.mode.value.title()} Mode (Windows)"

    @Property(str, constant=True)
    def wanInterface(self) -> str:
        return self._config.upstream_interface

    @Property(str, constant=True)
    def lanInterface(self) -> str:
        return self._config.downstream_interface

    @Property(str, constant=True)
    def downstreamSubnet(self) -> str:
        return ", ".join(self._config.downstream_subnets)

    @Slot(str)
    def navigate(self, page: str) -> None:
        if self._setup_required and page != "setup":
            self._status_message = "Complete Windows lab setup before opening experiments."
            self.changed.emit()
            return
        super().navigate(page)

    def _activate_generated_config(self, config: WindowsArpLabConfig) -> None:
        self._config = config
        self._backend = WindowsArpLabBackend(config, state_store=self._repository.set_active_state)
        self._devices = [
            NetworkDevice(
                id=device_id,
                ip=address,
                mac=config.victims[device_id].mac,
                detected_name=config.device_names.get(device_id) or _fallback_device_name(address),
                user_label=None,
                online=True,
                metric=DeviceMetric(),
                health_score=None,
            )
            for device_id, address in config.device_addresses.items()
        ]
        labels = self._repository.device_labels()
        for device in self._devices:
            device.user_label = labels.get(device.id) or device.user_label
        self._groups = [
            DeviceGroup(id=f"configured-{index}", name=name, device_ids=list(device_ids))
            for index, (name, device_ids) in enumerate(config.device_groups.items(), start=1)
        ]
        for group in self._groups:
            self._repository.save_device_group(group)
        self._selected_device_id = self._devices[0].id
        self._selected_group_id = self._groups[0].id if self._groups else ""
        self._protected_device_ids = set()
        self._excluded_device_ids = set()
        self._device_baselines = {device.id: DeviceMetric() for device in self._devices}
        self._device_peaks = {}
        self._current = MetricSnapshot(elapsed_seconds=0)
        self._network_health = 0
        self._baseline_network_health = 0
        self._last_engine_stats = WindowsEngineStats(
            devices={device.id: DeviceEngineStats() for device in self._devices}
        )
        self._last_device_stats = {device.id: DeviceEngineStats() for device in self._devices}
        self._executor.shutdown(wait=False, cancel_futures=True)
        self._executor = ThreadPoolExecutor(
            max_workers=max(1, min(16, len(self._devices))),
            thread_name_prefix="ChaosNet-Recovery-Probe",
        )
        self._probe_futures.clear()
        self._probe_started_at.clear()
        self._recovered_at.clear()
        self._scope = ChaosScope.ENTIRE_NETWORK

    @Property("QVariantList", constant=True)
    def scopeOptions(self) -> list[dict[str, str]]:
        options = [
            {
                "value": ChaosScope.ENTIRE_NETWORK.value,
                "label": "ENTIRE NETWORK",
                "description": "All authorized forwarded traffic in configured subnets.",
            }
        ]
        if self._devices:
            options.append(
                {
                    "value": ChaosScope.DEVICE.value,
                    "label": "DEVICE",
                    "description": "One configured downstream address.",
                }
            )
        if self._groups:
            options.append(
                {
                    "value": ChaosScope.DEVICE_GROUP.value,
                    "label": "DEVICE GROUP",
                    "description": "A configured or saved address group.",
                }
            )
        return options

    @Property("QVariantList", constant=True)
    def capabilityRows(self) -> list[dict[str, str]]:
        available = {
            "Latency",
            "Packet loss",
            "Jitter",
            "Bandwidth",
            "Blackout",
            "DNS failure",
            "MTU",
            "Entire network scope",
            "Device exclusions",
            "Gateway mode",
        }
        if self._devices:
            available.add("Device / group scope")
        if self._config.mode.value == "bridge":
            available.add("Bridge mode")
        names = [
            "Latency",
            "Packet loss",
            "Jitter",
            "Bandwidth",
            "Blackout",
            "DNS failure",
            "MTU",
            "Entire network scope",
            "Device / group scope",
            "Device exclusions",
            "Gateway mode",
            "Bridge mode",
        ]
        return [
            {
                "feature": name,
                "demo": "Available" if name != "Bridge mode" else "Unavailable",
                "real": "ACTIVE" if name in available else "Unavailable",
                "local": "Unavailable",
            }
            for name in names
        ]

    @Slot(str)
    def selectScope(self, value: str) -> None:
        if self._lifecycle.state not in {
            ExperimentState.IDLE,
            ExperimentState.COMPLETE,
            ExperimentState.RECOVERY_WARNING,
            ExperimentState.FAILED_TO_PREPARE,
        }:
            return
        if value == ChaosScope.LOCAL_HOST.value:
            self._status_message = "Local-host scope is not part of the forwarded Windows path."
            self.changed.emit()
            return
        super().selectScope(value)

    @Slot(str)
    def toggleDeviceExclusion(self, device_id: str) -> None:
        if device_id in self._protected_device_ids:
            self._status_message = (
                "This address is protected by the Windows configuration and cannot be impaired."
            )
            self.changed.emit()
            return
        super().toggleDeviceExclusion(device_id)
        self._status_message = (
            f"Real policy updated: {self.affectedDeviceCount} affected, "
            f"{self.excludedDeviceCount} excluded."
        )
        self.changed.emit()

    @Slot()
    def beginBaseline(self) -> None:
        if self._lifecycle.state not in {
            ExperimentState.IDLE,
            ExperimentState.COMPLETE,
            ExperimentState.RECOVERY_WARNING,
            ExperimentState.FAILED_TO_PREPARE,
        }:
            return
        if self._repository.active_state():
            self._lifecycle.transition(ExperimentState.PREPARING)
            self._lifecycle.transition(ExperimentState.FAILED_TO_PREPARE)
            self._status_message = (
                "Activation refused: unfinished backend ownership metadata exists. "
                "Reopen ChaosNet as administrator and use Recover Previous Session."
            )
            self.changed.emit()
            return
        self._events.clear()
        self._series = []
        self._samples = []
        self._device_results = []
        self._device_peaks = {}
        self._peak = None
        self._record = None
        self._phase_elapsed = 0
        self._total_elapsed = 0
        self._score = 0
        self._score_components = []
        self._recovery_steps = []
        self._real_experiment_id = f"CN-{uuid4().hex[:8].upper()}"
        for device in self._devices:
            device.metric = DeviceMetric()
            device.health_score = None
            device.experiment_state = DeviceRecoveryState.NORMAL
        self._lifecycle.transition(ExperimentState.PREPARING)
        try:
            policy = self._real_policy()
            asyncio.run(self._backend.apply(_PASS_THROUGH_PROFILE, policy))
        except Exception as error:
            self._lifecycle.transition(ExperimentState.FAILED_TO_PREPARE)
            self._status_message = f"Windows real baseline could not start: {error}"
            self._add_event(EventCategory.SYSTEM, self._status_message)
            self.changed.emit()
            return
        self._last_engine_stats = self._backend.stats()
        self._last_device_stats = {
            device_id: DeviceEngineStats(**vars_from_stats(stats))
            for device_id, stats in self._last_engine_stats.devices.items()
        }
        self._lifecycle.transition(ExperimentState.BASELINING)
        self._add_event(
            EventCategory.NETWORK,
            (
                "Zero-impairment allowlisted ARP relay active; packets are immediately relayed"
                if self.isArpLabMode
                else "Zero-impairment WinDivert baseline active; packets are immediately reinjected"
            ),
        )
        self._page = "live"
        self.pageChanged.emit()
        self._timer.start()
        self.changed.emit()

    @Slot()
    def startChaos(self) -> None:
        if self._lifecycle.state not in {ExperimentState.READY, ExperimentState.BASELINING}:
            return
        if self._lifecycle.state is ExperimentState.BASELINING:
            stats = self._backend.stats()
            self._baseline = calculate_baseline(self._samples) if self._samples else None
            self._device_baselines = {
                device.id: device.metric.model_copy(deep=True) for device in self._devices
            }
            self._baseline_network_health = self._calculate_network_health()
            self._network_health = self._baseline_network_health
            self._lifecycle.transition(ExperimentState.READY)
            self._status_message = (
                f"Baseline locked from {stats.captured_packets} forwarded packets."
            )
            self._add_event(EventCategory.EXPERIMENT, self._status_message)
        self._phase_elapsed = 0
        self._record = ExperimentRecord(
            id=self._real_experiment_id,
            profile_name=self._selected_profile,
            target=self.scopeTargetLabel.title(),
            scope=self._scope,
            target_ids=self._active_device_ids(),
            excluded_target_ids=sorted(self._excluded_device_ids),
            network_id=self._config.network_id,
            interface=f"{self._config.upstream_interface} -> {self._config.downstream_interface}",
            backend=self._backend.name,
            seed=self._real_experiment_id,
            baseline=self._baseline,
            detected_devices=len(self._devices),
            affected_devices=self.affectedDeviceCount,
            demo_data=False,
            network_state_before=self._network_snapshot(),
        )
        self._lifecycle.transition(ExperimentState.RUNNING)
        try:
            asyncio.run(self._backend.update(PRESET_PROFILES[self._selected_profile], 0))
        except Exception as error:
            self._cleanup_failed_running_state(f"Failed to activate Windows impairment: {error}")
            self.changed.emit()
            return
        for device in self._devices:
            if device.id in self._active_device_ids():
                device.experiment_state = DeviceRecoveryState.IMPAIRED
        self._add_event(
            EventCategory.NETWORK,
            (
                f"REAL {self.scopeLabel} impairment active through the isolated ARP relay"
                if self.isArpLabMode
                else f"REAL {self.scopeLabel} impairment active through Windows NETWORK_FORWARD"
            ),
        )
        self._timer.start()
        self.changed.emit()

    @Slot()
    def stopAndRecover(self) -> None:
        if self._lifecycle.state is not ExperimentState.RUNNING:
            return
        self._lifecycle.transition(ExperimentState.STOPPING)
        try:
            asyncio.run(self._backend.remove())
        except Exception as error:
            self._lifecycle.transition(ExperimentState.FAILED_TO_STOP)
            self._status_message = (
                f"STOP FAILED: {error}. Close ChaosNet, reopen it as administrator, "
                "and use Recover Previous Session."
            )
            self._add_event(EventCategory.RECOVERY, self._status_message)
            self.changed.emit()
            return
        self._lifecycle.transition(ExperimentState.RECOVERY)
        self._phase_elapsed = 0
        self._last_probe_retry = 0
        self._probe_futures.clear()
        self._probe_started_at.clear()
        self._recovered_at.clear()
        for device_id in self._active_device_ids():
            device = self._device_by_id(device_id)
            if device:
                device.experiment_state = DeviceRecoveryState.RECOVERING
                self._start_probe(device_id)
        self._recovery_steps = [
            {
                "name": (
                    "Corrective ARP replies sent"
                    if self.isArpLabMode
                    else "WinDivert handle closed"
                ),
                "done": True,
                "time": "verified",
            },
            {"name": "Delayed queue flushed", "done": True, "time": "verified"},
            {"name": "Affected devices reachable", "done": False, "time": "—"},
        ]
        self._add_event(
            EventCategory.RECOVERY,
            (
                "Allowlisted relay stopped and corrective ARP replies sent; recovery probes started"
                if self.isArpLabMode
                else "Owned diversion handle closed; bounded ICMP recovery probes started"
            ),
        )
        self.changed.emit()

    @Slot()
    def resetExperiment(self) -> None:
        if self._backend.engine is not None:
            try:
                asyncio.run(self._backend.remove())
            except Exception as error:
                self._status_message = f"Cannot reset until cleanup succeeds: {error}"
                self.changed.emit()
                return
        if self._lifecycle.state in {
            ExperimentState.FAILED_TO_PREPARE,
            ExperimentState.FAILED_TO_APPLY,
            ExperimentState.FAILED_TO_STOP,
        }:
            self._lifecycle.transition(ExperimentState.IDLE)
            self._page = "overview"
            self.pageChanged.emit()
            self.changed.emit()
            return
        super().resetExperiment()

    @Slot()
    def replayLast(self) -> None:
        if not self._history:
            self._status_message = "No completed experiment is available to replay."
            self.changed.emit()
            return
        profile = str(self._history[0]["profile"])
        if profile not in PRESET_PROFILES:
            self._status_message = "The saved profile is unavailable in this release."
            self.changed.emit()
            return
        scope = ChaosScope(str(self._history[0]["scope"]))
        if scope is ChaosScope.LOCAL_HOST:
            scope = ChaosScope.ENTIRE_NETWORK
        self._selected_profile = profile
        self._scope = scope
        self.beginBaseline()

    @Slot()
    def shutdown(self) -> None:
        self._timer.stop()
        if self._backend.engine is not None:
            try:
                asyncio.run(self._backend.remove())
            except Exception:
                pass
        self._executor.shutdown(wait=False, cancel_futures=True)

    def _tick(self) -> None:
        self._phase_elapsed += 0.2
        self._total_elapsed += 0.2
        state = self._lifecycle.state
        if state is ExperimentState.BASELINING:
            stats = self._backend.stats()
            if stats.last_error:
                asyncio.run(self._backend.remove())
                self._lifecycle.transition(ExperimentState.FAILED_TO_PREPARE)
                self._timer.stop()
                self._status_message = f"Windows baseline engine failed: {stats.last_error}"
                self._add_event(EventCategory.SYSTEM, self._status_message)
                self.changed.emit()
                return
            sample = self._real_sample("BASELINE")
            self._samples.append(sample)
            self._set_current(sample, phase="BASELINE")
            if self._phase_elapsed >= self._baseline_duration:
                stats = self._backend.stats()
                if stats.captured_packets == 0:
                    asyncio.run(self._backend.remove())
                    self._lifecycle.transition(ExperimentState.FAILED_TO_PREPARE)
                    self._timer.stop()
                    self._status_message = (
                        "No forwarded packets were observed. Verify the Windows gateway/bridge path "
                        "and generate test-client traffic before retrying."
                    )
                    self._add_event(EventCategory.NETWORK, self._status_message)
                else:
                    self._baseline = calculate_baseline(self._samples)
                    self._device_baselines = {
                        device.id: device.metric.model_copy(deep=True) for device in self._devices
                    }
                    self._baseline_network_health = self._calculate_network_health()
                    self._network_health = self._baseline_network_health
                    self._lifecycle.transition(ExperimentState.READY)
                    self._timer.stop()
                    self._status_message = (
                        f"Real baseline locked from {stats.captured_packets} forwarded packets."
                    )
                    self._add_event(EventCategory.EXPERIMENT, self._status_message)
        elif state is ExperimentState.RUNNING:
            profile = PRESET_PROFILES[self._selected_profile]
            stats = self._backend.stats()
            if stats.last_error:
                self._timer.stop()
                self._cleanup_failed_running_state(
                    f"Windows packet engine failed: {stats.last_error}"
                )
                self._add_event(EventCategory.SYSTEM, self._status_message)
                self.changed.emit()
                return
            try:
                asyncio.run(self._backend.update(profile, self._phase_elapsed))
            except Exception as error:
                self._timer.stop()
                self._cleanup_failed_running_state(f"Windows impairment update failed: {error}")
                self.changed.emit()
                return
            sample = self._real_sample("CHAOS")
            self._set_current(sample, phase="CHAOS")
            self._update_peak(sample)
            if self._phase_elapsed >= profile.duration_seconds:
                self.stopAndRecover()
        elif state is ExperimentState.RECOVERY:
            self._update_real_recovery()
        self.changed.emit()

    def _cleanup_failed_running_state(self, message: str) -> None:
        try:
            asyncio.run(self._backend.remove())
        except Exception as cleanup_error:
            self._lifecycle.transition(ExperimentState.STOPPING)
            self._lifecycle.transition(ExperimentState.FAILED_TO_STOP)
            self._status_message = f"{message}; cleanup failed: {cleanup_error}"
            return
        self._lifecycle.transition(ExperimentState.FAILED_TO_APPLY)
        cleanup = "corrective ARP cleanup completed" if self.isArpLabMode else "owned handle closed"
        self._status_message = f"{message}; {cleanup}"

    def _real_sample(self, phase: str) -> MetricSnapshot:
        stats = self._backend.stats()
        previous = self._last_engine_stats
        packets = max(0, stats.captured_packets - previous.captured_packets)
        byte_count = max(0, stats.captured_bytes - previous.captured_bytes)
        dropped = max(0, stats.dropped_packets - previous.dropped_packets)
        delayed = max(0, stats.delayed_packets - previous.delayed_packets)
        delay_total = max(0, stats.applied_delay_ms - previous.applied_delay_ms)
        sample = MetricSnapshot(
            elapsed_seconds=self._total_elapsed,
            latency_ms=delay_total / delayed if delayed else 0,
            jitter_ms=(
                interpolate_profile(
                    PRESET_PROFILES[self._selected_profile], self._phase_elapsed
                ).jitter_ms
                if phase == "CHAOS"
                else 0
            ),
            loss_percent=100 * dropped / packets if packets else 0,
            throughput_mbps=byte_count * 8 / 0.2 / 1_000_000,
            connections=packets,
        )
        self._update_real_devices(stats)
        self._last_engine_stats = stats
        return sample

    def _update_real_devices(self, stats: WindowsEngineStats) -> None:
        for device in self._devices:
            current = stats.devices.get(device.id, DeviceEngineStats())
            previous = self._last_device_stats.get(device.id, DeviceEngineStats())
            packets = max(0, current.packets - previous.packets)
            byte_count = max(0, current.bytes - previous.bytes)
            dropped = max(0, current.dropped_packets - previous.dropped_packets)
            delayed = max(0, current.delayed_packets - previous.delayed_packets)
            delay_total = max(0, current.applied_delay_ms - previous.applied_delay_ms)
            device.metric = DeviceMetric(
                latency_ms=delay_total / delayed if delayed else 0,
                loss_percent=100 * dropped / packets if packets else 0,
                traffic_mbps=byte_count * 8 / 0.2 / 1_000_000,
                connections=None,
                failures=current.dropped_packets + current.queue_overflow_drops,
                reachable=True if packets else device.metric.reachable,
                probe_success=device.metric.probe_success,
            )
            if packets:
                device.online = True
            baseline = self._device_baselines.get(device.id)
            device.health_score = calculate_device_health(device.metric, baseline)
            if (
                self._lifecycle.state is ExperimentState.RUNNING
                and device.id in self._active_device_ids()
            ):
                device.experiment_state = DeviceRecoveryState.IMPAIRED
                peak = self._device_peaks.get(device.id)
                if peak is None or (device.metric.latency_ms or 0) >= (peak.latency_ms or 0):
                    self._device_peaks[device.id] = device.metric.model_copy(deep=True)
            self._last_device_stats[device.id] = DeviceEngineStats(**vars_from_stats(current))
        self._network_health = self._calculate_network_health()

    def _start_probe(self, device_id: str) -> None:
        device = self._device_by_id(device_id)
        if device is None:
            return
        self._probe_started_at[device_id] = self._phase_elapsed
        self._probe_futures[device_id] = self._executor.submit(self._probe_function, device.ip)

    def _update_real_recovery(self) -> None:
        for device_id, future in list(self._probe_futures.items()):
            if not future.done():
                continue
            device = self._device_by_id(device_id)
            success = bool(future.result())
            del self._probe_futures[device_id]
            if device is None:
                continue
            if success:
                self._recovered_at[device_id] = self._phase_elapsed
                device.metric.reachable = True
                device.metric.probe_success = True
                device.online = True
                device.experiment_state = DeviceRecoveryState.RECOVERED
                device.health_score = calculate_device_health(
                    device.metric, self._device_baselines.get(device_id)
                )
                self._add_event(
                    EventCategory.DEVICE,
                    f"{device.display_name} reachable after {self._phase_elapsed:.1f} seconds",
                    subject_type="device",
                    subject_id=device_id,
                )
            else:
                device.metric.reachable = False
                device.metric.probe_success = False
                device.online = False
                device.experiment_state = DeviceRecoveryState.RECOVERY_WARNING
        active = self._active_device_ids()
        if all(device_id in self._recovered_at for device_id in active):
            self._recovery_steps[-1] = {
                "name": "Affected devices reachable",
                "done": True,
                "time": f"{self._phase_elapsed:.1f} s",
            }
            self._complete_real_experiment()
            return
        if self._phase_elapsed - self._last_probe_retry >= 1.0:
            self._last_probe_retry = self._phase_elapsed
            for device_id in active:
                if device_id not in self._recovered_at and device_id not in self._probe_futures:
                    self._start_probe(device_id)
        if self._phase_elapsed >= 15:
            self._timer.stop()
            self._lifecycle.transition(ExperimentState.RECOVERY_WARNING)
            self._status_message = (
                "WinDivert cleanup is verified, but one or more configured devices did not "
                "answer bounded ICMP recovery probes."
            )
            self._finish_record(cleanup_verified=True)

    def _complete_real_experiment(self) -> None:
        self._timer.stop()
        self._lifecycle.transition(ExperimentState.COMPLETE)
        recovery_seconds = max(self._recovered_at.values(), default=self._phase_elapsed)
        self._score, components = calculate_recovery_score(
            recovery_seconds=recovery_seconds,
            residual_latency_percent=0,
            residual_loss_percent=0,
            cleanup_verified=True,
        )
        self._score_components = [
            {"name": key, "value": value} for key, value in components.items()
        ]
        self._finish_record(cleanup_verified=True)
        self._status_message = (
            f"Windows real path recovered; {len(self._recovered_at)} configured devices "
            "answered bounded probes."
        )

    def _finish_record(self, *, cleanup_verified: bool) -> None:
        self._device_results = []
        for device_id in self._active_device_ids():
            device = self._device_by_id(device_id)
            if device is None:
                continue
            result = DeviceExperimentResult(
                device_id=device.id,
                device_name=device.display_name,
                ip=device.ip,
                baseline=self._device_baselines.get(device.id, DeviceMetric()),
                peak=self._device_peaks.get(device.id),
                recovered=device.metric.model_copy(deep=True),
                recovery_seconds=self._recovered_at.get(device.id),
                connection_interruptions=device.metric.failures,
            )
            result.recovery_score = calculate_device_recovery_score(result)
            self._device_results.append(result)
        if self._record is None:
            return
        self._record.completed_at = datetime.now(UTC)
        self._record.peak = self._peak
        self._record.recovered = self._baseline
        self._record.recovery_score = self._score
        self._record.recovery_seconds = max(
            self._recovered_at.values(), default=self._phase_elapsed
        )
        self._record.cleanup_verified = cleanup_verified
        self._record.device_results = self._device_results
        self._record.network_state_after = self._network_snapshot()
        self._repository.save(self._record)
        self._load_history()
        self.changed.emit()

    def _real_policy(self) -> ChaosPolicy:
        return ChaosPolicy(
            experiment_id=self._real_experiment_id,
            scope=self._scope,
            network_id=self._config.network_id,
            target_ids=self._active_device_ids(),
            excluded_target_ids=sorted(self._excluded_device_ids),
        )

    def _network_snapshot(self) -> NetworkStateSnapshot:
        return NetworkStateSnapshot(
            interfaces=[
                self._config.upstream_interface,
                self._config.downstream_interface,
            ],
            routing_state=(
                "Allowlist-only Npcap hairpin relay"
                if self.isArpLabMode
                else "Windows forwarding topology preconfigured by operator"
            ),
            upstream_gateway=(
                self._config.gateway.ipv4
                if isinstance(self._config, WindowsArpLabConfig)
                else "Windows configured default route"
            ),
            dns_configuration="Unchanged by ChaosNet",
            backend_owned_rule_ids=[],
            known_downstream_device_ids=[device.id for device in self._devices],
            deployment_mode=self._config.mode,
        )

    def _device_to_view(self, device) -> dict[str, object]:
        view = super()._device_to_view(device)
        measured = (
            (device.metric.latency_ms or 0) > 0
            or (device.metric.loss_percent or 0) > 0
            or device.metric.failures > 0
        )
        if measured:
            view["observedImpact"] = "Real engine counters recorded delay or packet loss"
        elif device.experiment_state is DeviceRecoveryState.IMPAIRED:
            view["observedImpact"] = "Targeted; no matching packet observed in this sample"
        else:
            view["observedImpact"] = "No measured degradation"
        return view


class WindowsSetupController(QObject):
    """UI-only setup model that provisions a WindowsLabController in memory."""

    changed = Signal()
    inventoryLoaded = Signal(object, object)
    npcapInstallerReady = Signal(str)
    npcapInstallerFailed = Signal(str)

    def __init__(
        self,
        lab: WindowsLabController,
        inventory: WindowsNetworkInventory,
        *,
        inventory_provider=discover_windows_network,
        prerequisite_provider=windows_prerequisites,
    ) -> None:
        super().__init__(lab)
        self._lab = lab
        self._inventory = inventory
        self._inventory_provider = inventory_provider
        self._prerequisite_provider = prerequisite_provider
        self._prerequisites = prerequisite_provider()
        self._selected: set[str] = set()
        self._authorized = False
        self._max_duration = 300
        self._refreshing = False
        self._npcap_installing = False
        self._waiting_for_npcap = False
        self._npcap_install_message = self._prerequisites.npcap_message
        self.inventoryLoaded.connect(self._apply_refresh)
        self.npcapInstallerReady.connect(self._open_downloaded_npcap_installer)
        self.npcapInstallerFailed.connect(self._apply_npcap_install_failure)

    @Property(bool, notify=changed)
    def networkReady(self) -> bool:
        return self._inventory.ready

    @Property(str, notify=changed)
    def networkMessage(self) -> str:
        return self._inventory.message

    @Property(str, notify=changed)
    def interfaceName(self) -> str:
        return self._inventory.interface or "Not detected"

    @Property(str, notify=changed)
    def localIPv4(self) -> str:
        return self._inventory.ipv4 or "Unavailable"

    @Property(str, notify=changed)
    def subnet(self) -> str:
        return self._inventory.subnet or "Unavailable"

    @Property(str, notify=changed)
    def gateway(self) -> str:
        return self._inventory.gateway_ipv4 or "Unavailable"

    @Property(str, notify=changed)
    def gatewayMac(self) -> str:
        return self._inventory.gateway_mac or "Not observed"

    @Property(bool, notify=changed)
    def scapyReady(self) -> bool:
        return self._prerequisites.scapy_ready

    @Property(bool, notify=changed)
    def npcapReady(self) -> bool:
        return self._prerequisites.npcap_ready

    @Property(bool, notify=changed)
    def administrator(self) -> bool:
        return self._prerequisites.administrator

    @Property(bool, notify=changed)
    def authorized(self) -> bool:
        return self._authorized

    @Property(int, notify=changed)
    def selectedCount(self) -> int:
        return len(self._selected)

    @Property(int, notify=changed)
    def maxDuration(self) -> int:
        return self._max_duration

    @Property(bool, notify=changed)
    def recoveryPending(self) -> bool:
        return self._lab._repository.active_state() is not None

    @Property(bool, notify=changed)
    def refreshing(self) -> bool:
        return self._refreshing

    @Property(bool, notify=changed)
    def npcapInstalling(self) -> bool:
        return self._npcap_installing

    @Property(bool, notify=changed)
    def waitingForNpcap(self) -> bool:
        return self._waiting_for_npcap

    @Property(str, notify=changed)
    def npcapInstallMessage(self) -> str:
        return self._npcap_install_message or self._prerequisites.npcap_message

    @Property(bool, notify=changed)
    def legacyWinPcap(self) -> bool:
        return self._prerequisites.legacy_winpcap

    @Property(int, notify=changed)
    def discoveryHostCount(self) -> int:
        try:
            network = ipaddress.ip_network(self._inventory.subnet)
        except ValueError:
            return 0
        return max(0, network.num_addresses - 3)

    @Property("QVariantList", notify=changed)
    def devices(self) -> list[dict[str, object]]:
        gateway = self._inventory.gateway_ipv4
        return [
            {
                "id": device.ipv4,
                "name": (
                    "Default gateway"
                    if device.ipv4 == gateway
                    else device.hostname or _fallback_device_name(device.ipv4)
                ),
                "ip": device.ipv4,
                "mac": device.mac,
                "kind": device.kind.title(),
                "protected": device.ipv4 == gateway,
                "targetable": device.ipv4 != gateway,
                "selected": device.ipv4 in self._selected,
            }
            for device in self._inventory.devices
        ]

    @Property(bool, notify=changed)
    def canContinue(self) -> bool:
        prerequisites = self._prerequisites
        return bool(
            self._lab._setup_required
            and self._inventory.ready
            and prerequisites.scapy_ready
            and prerequisites.npcap_ready
            and prerequisites.administrator
            and not self.recoveryPending
            and self._authorized
            and self._selected
        )

    @Property(str, notify=changed)
    def blocker(self) -> str:
        if not self._inventory.ready:
            return self._inventory.message
        if not self._prerequisites.scapy_ready:
            return "Scapy is not installed. Install the ChaosNet Windows ARP dependency."
        if not self._prerequisites.npcap_ready:
            return self._prerequisites.npcap_message + " Install it below, then check again."
        if not self._prerequisites.administrator:
            return "Administrator access is required. Restart from the button above."
        if self.recoveryPending:
            return "Recover the unfinished Windows relay session before configuring new targets."
        if not self._selected:
            return "Select at least one observed device."
        if not self._authorized:
            return "Confirm that this is an authorized isolated lab."
        return "Ready to configure the selected real Windows targets."

    @Slot()
    def refresh(self) -> None:
        if not self._lab._setup_required or self._refreshing:
            return
        self._refreshing = True
        self._lab._status_message = "Checking the active Windows network and neighbor cache..."
        self._lab.changed.emit()
        self.changed.emit()
        threading.Thread(
            target=self._load_inventory,
            name="ChaosNet-Network-Inventory",
            daemon=True,
        ).start()

    def _load_inventory(self) -> None:
        try:
            inventory = self._inventory_provider()
            prerequisites = self._prerequisite_provider()
        except Exception as error:
            inventory = WindowsNetworkInventory(False, f"Windows network refresh failed: {error}")
            prerequisites = self._prerequisites
        self.inventoryLoaded.emit(inventory, prerequisites)

    @Slot(object, object)
    def _apply_refresh(self, inventory: WindowsNetworkInventory, prerequisites) -> None:
        self._inventory = inventory
        self._prerequisites = prerequisites
        if prerequisites.npcap_ready:
            self._waiting_for_npcap = False
        self._npcap_install_message = prerequisites.npcap_message
        self._refreshing = False
        targetable = {
            device.ipv4
            for device in self._inventory.devices
            if device.ipv4 != self._inventory.gateway_ipv4
        }
        self._selected &= targetable
        self._lab._status_message = self._inventory.message
        self._lab.changed.emit()
        self.changed.emit()

    @Slot(str)
    def toggleTarget(self, ipv4: str) -> None:
        if not self._lab._setup_required:
            return
        device = next((item for item in self._inventory.devices if item.ipv4 == ipv4), None)
        if device is None or ipv4 == self._inventory.gateway_ipv4:
            self._lab._status_message = "The local host and default gateway remain protected."
        elif ipv4 in self._selected:
            self._selected.remove(ipv4)
            self._lab._status_message = f"Removed {ipv4} from the target allowlist."
        elif len(self._selected) >= 8:
            self._lab._status_message = "The controlled Windows relay is limited to eight targets."
        else:
            self._selected.add(ipv4)
            self._lab._status_message = f"Selected {ipv4} as an explicit lab target."
        self._lab.changed.emit()
        self.changed.emit()

    @Slot(bool)
    def setAuthorization(self, authorized: bool) -> None:
        self._authorized = authorized
        self.changed.emit()

    @Slot(int)
    def setMaxDuration(self, seconds: int) -> None:
        self._max_duration = max(10, min(600, seconds))
        self.changed.emit()

    @Slot()
    def openNpcapDownload(self) -> None:
        QDesktopServices.openUrl(QUrl(_NPCAP_DOWNLOAD_PAGE))

    @Slot()
    def installNpcap(self) -> None:
        if self._prerequisites.npcap_ready or self._npcap_installing:
            return
        self._npcap_installing = True
        self._npcap_install_message = (
            f"Downloading the official signed Npcap {_NPCAP_VERSION} installer..."
        )
        self._lab._status_message = self._npcap_install_message
        self._lab.changed.emit()
        self.changed.emit()
        threading.Thread(
            target=self._download_npcap_installer,
            name="ChaosNet-Npcap-Installer",
            daemon=True,
        ).start()

    def _download_npcap_installer(self) -> None:
        try:
            installer = _download_official_npcap_installer()
        except Exception as error:
            self.npcapInstallerFailed.emit(str(error))
            return
        self.npcapInstallerReady.emit(str(installer))

    @Slot(str)
    def _open_downloaded_npcap_installer(self, installer: str) -> None:
        self._npcap_installing = False
        if QDesktopServices.openUrl(QUrl.fromLocalFile(installer)):
            self._waiting_for_npcap = True
            self._npcap_install_message = "Official Npcap installer opened. Complete it; ChaosNet will detect it automatically."
        else:
            self._waiting_for_npcap = False
            self._npcap_install_message = (
                "Windows could not open the installer. Use Open official site instead."
            )
        self._lab._status_message = self._npcap_install_message
        self._lab.changed.emit()
        self.changed.emit()

    @Slot(str)
    def _apply_npcap_install_failure(self, message: str) -> None:
        self._npcap_installing = False
        self._waiting_for_npcap = False
        self._npcap_install_message = (
            f"Npcap download was not opened: {message}. Use Open official site instead."
        )
        self._lab._status_message = self._npcap_install_message
        self._lab.changed.emit()
        self.changed.emit()

    @Slot()
    def checkNpcap(self) -> None:
        if not self._waiting_for_npcap:
            return
        prerequisites = self._prerequisite_provider()
        self._prerequisites = prerequisites
        if prerequisites.npcap_ready:
            self._waiting_for_npcap = False
            self._npcap_install_message = "Npcap installed and ready."
            self._lab._status_message = self._npcap_install_message
            self._lab.changed.emit()
        self.changed.emit()

    @Slot()
    def restartElevated(self) -> None:
        if self._prerequisites.administrator:
            return
        result = ctypes.windll.shell32.ShellExecuteW(
            None,
            "runas",
            sys.executable,
            "-m chaosnet",
            str(Path.cwd()),
            1,
        )
        if result > 32:
            QCoreApplication.quit()
        else:
            self._lab._status_message = "Windows declined the administrator restart request."
            self._lab.changed.emit()

    @Slot()
    def recoverPreviousSession(self) -> None:
        if not self.recoveryPending:
            return
        if not (
            self._prerequisites.scapy_ready
            and self._prerequisites.npcap_ready
            and self._prerequisites.administrator
        ):
            self._lab._status_message = "Recovery requires Scapy, Npcap, and administrator access."
            self._lab.changed.emit()
            return
        generated_path = data_directory() / "windows-arp-lab.generated.json"
        if not generated_path.exists():
            self._lab._status_message = (
                "The exact prior target map is unavailable, so safe corrective recovery cannot run."
            )
            self._lab.changed.emit()
            return
        try:
            config = WindowsArpLabConfig.from_json_file(generated_path)
            WindowsArpLabBackend(
                config, state_store=self._lab._repository.set_active_state
            ).restore_only()
            self._lab._repository.set_active_state(None)
        except Exception as error:
            self._lab._status_message = f"Windows relay recovery failed: {error}"
            self._lab.changed.emit()
            return
        self._lab._status_message = (
            "Corrective ARP replies were sent to the exact prior peers; recovery is clear."
        )
        self._lab._add_event(
            EventCategory.RECOVERY,
            "UI recovery restored the prior exact gateway and victim ARP mappings",
        )
        self._lab.changed.emit()
        self.changed.emit()

    @Slot()
    def configure(self) -> None:
        if not self.canContinue:
            self._lab._status_message = self.blocker
            self._lab.changed.emit()
            return
        selected = {
            device.ipv4: device
            for device in self._inventory.devices
            if device.ipv4 in self._selected
        }
        if len(selected) != len(self._selected):
            self._lab._status_message = (
                "The observed device list changed. Refresh and select again."
            )
            self._lab.changed.emit()
            return
        victim_ids = {_device_id(ipv4): device for ipv4, device in selected.items()}
        config = WindowsArpLabConfig(
            enabled=True,
            authorization_acknowledgement=ARP_LAB_AUTHORIZATION,
            isolated_lab=True,
            network_id=f"windows-lab-{self._inventory.subnet.replace('/', '-')}",
            upstream_interface=self._inventory.interface,
            downstream_interface=self._inventory.interface,
            downstream_subnets=[self._inventory.subnet],
            redirector=ArpLabPeer(ipv4=self._inventory.ipv4, mac=self._inventory.mac),
            gateway=ArpLabPeer(
                ipv4=self._inventory.gateway_ipv4,
                mac=self._inventory.gateway_mac,
            ),
            victims={
                device_id: ArpLabPeer(ipv4=device.ipv4, mac=device.mac)
                for device_id, device in victim_ids.items()
            },
            device_names={
                device_id: device.hostname or _fallback_device_name(device.ipv4)
                for device_id, device in victim_ids.items()
            },
            protected_addresses=[self._inventory.ipv4],
            device_groups={"Selected lab targets": list(victim_ids)},
            state_database_path=str(self._lab._setup_state_path),
            max_duration_seconds=self._max_duration,
        )
        generated_path = data_directory() / "windows-arp-lab.generated.json"
        generated_path.write_text(config.model_dump_json(indent=2), encoding="utf-8")
        self._lab._activate_generated_config(config)
        self._lab._setup_required = False
        self._lab._page = "overview"
        self._lab._status_message = (
            f"Real Windows lab configured for {len(config.victims)} selected target(s). "
            "No redirection is active until Begin Baseline."
        )
        self._lab._events.clear()
        self._lab._add_event(
            EventCategory.SYSTEM,
            "UI-generated Windows target allowlist saved; packet interception remains inactive",
        )
        self._lab.pageChanged.emit()
        self._lab.changed.emit()
        self.changed.emit()


def _empty_inventory() -> WindowsNetworkInventory:
    return WindowsNetworkInventory(False, "Interactive Windows setup is not active.")


def _draft_arp_config(inventory: WindowsNetworkInventory) -> WindowsArpLabConfig:
    if inventory.ready:
        interface = inventory.interface
        subnet = inventory.subnet
        redirector = ArpLabPeer(ipv4=inventory.ipv4, mac=inventory.mac)
        gateway = ArpLabPeer(ipv4=inventory.gateway_ipv4, mac=inventory.gateway_mac)
    else:
        interface = inventory.interface or "Unavailable"
        subnet = "192.168.250.0/24"
        redirector = ArpLabPeer(ipv4="192.168.250.2", mac="02:00:00:00:fa:02")
        gateway = ArpLabPeer(ipv4="192.168.250.1", mac="02:00:00:00:fa:01")
    return WindowsArpLabConfig(
        enabled=False,
        network_id="windows-lab-setup",
        upstream_interface=interface,
        downstream_interface=interface,
        downstream_subnets=[subnet],
        redirector=redirector,
        gateway=gateway,
        victims={},
        protected_addresses=[redirector.ipv4],
        state_database_path=str(data_directory() / "chaosnet-arp-lab.db"),
    )


def _device_id(ipv4: str) -> str:
    return "device-" + ipv4.replace(".", "-")


def _fallback_device_name(ipv4: str) -> str:
    return f"Device {ipv4.rsplit('.', 1)[-1]}"


def _download_official_npcap_installer() -> Path:
    if os.name != "nt":
        raise RuntimeError("Npcap installation is only available on Windows")
    directory = Path(tempfile.gettempdir()) / "ChaosNet"
    directory.mkdir(parents=True, exist_ok=True)
    installer = directory / f"npcap-{_NPCAP_VERSION}.exe"
    partial = installer.with_suffix(".download")
    if installer.exists():
        try:
            _verify_npcap_authenticode(installer)
        except RuntimeError:
            installer.unlink(missing_ok=True)
        else:
            return installer
    request = urllib.request.Request(
        _NPCAP_INSTALLER_URL,
        headers={"User-Agent": "ChaosNet/0.3 Npcap setup"},
    )
    received = 0
    try:
        with urllib.request.urlopen(request, timeout=30) as response, partial.open("wb") as target:
            while chunk := response.read(64 * 1024):
                received += len(chunk)
                if received > _MAX_NPCAP_INSTALLER_BYTES:
                    raise RuntimeError("official installer exceeded the expected size limit")
                target.write(chunk)
        if received < 128 * 1024 or partial.read_bytes()[:2] != b"MZ":
            raise RuntimeError("official download was not a valid Windows executable")
        partial.replace(installer)
        _verify_npcap_authenticode(installer)
    except Exception:
        partial.unlink(missing_ok=True)
        installer.unlink(missing_ok=True)
        raise
    return installer


def _verify_npcap_authenticode(installer: Path) -> None:
    escaped = str(installer).replace("'", "''")
    script = (
        f"$signature = Get-AuthenticodeSignature -LiteralPath '{escaped}'; "
        "Write-Output $signature.Status; "
        "Write-Output $signature.SignerCertificate.Subject"
    )
    completed = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    rows = [row.strip() for row in completed.stdout.splitlines() if row.strip()]
    signer = rows[1] if len(rows) > 1 else ""
    if completed.returncode or not rows or rows[0].casefold() != "valid":
        raise RuntimeError("the downloaded installer did not have a valid Authenticode signature")
    if "nmap" not in signer.casefold() and "insecure.com" not in signer.casefold():
        raise RuntimeError("the downloaded installer was not signed by the Npcap publisher")


def vars_from_stats(stats: DeviceEngineStats) -> dict[str, int | float]:
    return {
        "packets": stats.packets,
        "bytes": stats.bytes,
        "delayed_packets": stats.delayed_packets,
        "dropped_packets": stats.dropped_packets,
        "queue_overflow_drops": stats.queue_overflow_drops,
        "applied_delay_ms": stats.applied_delay_ms,
    }


def _ping_address(address: str) -> bool:
    completed = subprocess.run(
        ["ping.exe", "-n", "1", "-w", "800", address],
        check=False,
        capture_output=True,
        timeout=2,
        shell=False,
    )
    return completed.returncode == 0
