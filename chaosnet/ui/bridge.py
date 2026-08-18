from __future__ import annotations

import math
import random
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import (
    Property,
    QAbstractListModel,
    QByteArray,
    QModelIndex,
    QObject,
    Qt,
    QTimer,
    Signal,
    Slot,
)

from chaosnet.backends.demo_network import (
    DEMO_RECOVERY_SECONDS,
    DEMO_SENSITIVITY,
    build_demo_devices,
    build_demo_groups,
)
from chaosnet.core.events import EventCategory, TimelineEvent
from chaosnet.core.lifecycle import Lifecycle
from chaosnet.core.state import ExperimentState
from chaosnet.experiments.baseline import calculate_baseline
from chaosnet.experiments.network import (
    calculate_device_health,
    calculate_device_recovery_score,
    rank_device_resilience,
)
from chaosnet.experiments.profiles import PRESET_PROFILES, interpolate_profile
from chaosnet.experiments.recovery import RecoveryDetector, calculate_recovery_score
from chaosnet.models.experiment import ExperimentRecord, MetricSnapshot
from chaosnet.models.network import (
    ChaosScope,
    DeploymentMode,
    DeviceExperimentResult,
    DeviceGroup,
    DeviceMetric,
    DeviceRecoveryState,
    NetworkStateSnapshot,
    OwnedBackendRule,
)
from chaosnet.reporting.report import export_reports
from chaosnet.storage.database import create_session_factory, data_directory
from chaosnet.storage.repositories import ExperimentRepository


class EventListModel(QAbstractListModel):
    TimeRole = Qt.ItemDataRole.UserRole + 1
    CategoryRole = Qt.ItemDataRole.UserRole + 2
    MessageRole = Qt.ItemDataRole.UserRole + 3
    SubjectTypeRole = Qt.ItemDataRole.UserRole + 4
    SubjectIdRole = Qt.ItemDataRole.UserRole + 5

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._events: list[TimelineEvent] = []

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self._events)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self._events):
            return None
        event = self._events[index.row()]
        if role == self.TimeRole:
            return event.timestamp.astimezone().strftime("%H:%M:%S.%f")[:-3]
        if role == self.CategoryRole:
            return event.category.value
        if role == self.MessageRole:
            return event.message
        if role == self.SubjectTypeRole:
            return event.subject_type
        if role == self.SubjectIdRole:
            return event.subject_id or ""
        return None

    def roleNames(self) -> dict[int, QByteArray]:
        return {
            self.TimeRole: QByteArray(b"eventTime"),
            self.CategoryRole: QByteArray(b"category"),
            self.MessageRole: QByteArray(b"message"),
            self.SubjectTypeRole: QByteArray(b"subjectType"),
            self.SubjectIdRole: QByteArray(b"subjectId"),
        }

    def append(self, event: TimelineEvent) -> None:
        if len(self._events) >= 1_000:
            self.beginRemoveRows(QModelIndex(), 0, 99)
            del self._events[:100]
            self.endRemoveRows()
        row = len(self._events)
        self.beginInsertRows(QModelIndex(), row, row)
        self._events.append(event)
        self.endInsertRows()

    def clear(self) -> None:
        self.beginResetModel()
        self._events.clear()
        self.endResetModel()


class DemoLabController(QObject):
    changed = Signal()
    pageChanged = Signal()
    eventsChanged = Signal()
    commandPaletteChanged = Signal()
    reportExported = Signal(str)

    def __init__(self, *, database_path: Path | None = None) -> None:
        super().__init__()
        self._events = EventListModel(self)
        self._timer = QTimer(self)
        self._timer.setInterval(200)
        self._timer.timeout.connect(self._tick)
        self._page = "overview"
        self._lifecycle = Lifecycle()
        self._selected_profile = "Unstable Home Network"
        self._scope = ChaosScope.ENTIRE_NETWORK
        self._network_id = "demo-authorized-lan"
        self._interface = "DEMO-LAN"
        self._deployment_mode = "Gateway Mode (Demo)"
        self._devices = build_demo_devices()
        self._groups = build_demo_groups()
        self._selected_device_id = self._devices[0].id
        self._selected_group_id = self._groups[0].id
        self._excluded_device_ids: set[str] = set()
        self._device_baselines = {
            device.id: device.metric.model_copy(deep=True) for device in self._devices
        }
        self._device_peaks: dict[str, DeviceMetric] = {}
        self._device_results: list[DeviceExperimentResult] = []
        self._network_health = 98
        self._baseline_network_health = 98
        self._baseline_duration = 15
        self._phase_elapsed = 0.0
        self._total_elapsed = 0.0
        self._rng = random.Random(739201)
        self._seed = "CN-739201"
        self._samples: list[MetricSnapshot] = []
        self._series: list[dict[str, float | str]] = []
        self._baseline: MetricSnapshot | None = None
        self._peak: MetricSnapshot | None = None
        self._current = MetricSnapshot(
            elapsed_seconds=0,
            latency_ms=11.2,
            jitter_ms=1.4,
            loss_percent=0,
            dns_ms=18.5,
            http_ms=73,
            throughput_mbps=sum(device.metric.traffic_mbps or 0 for device in self._devices),
            connections=sum(device.metric.connections or 0 for device in self._devices),
        )
        self._detector: RecoveryDetector | None = None
        self._recovery_steps: list[dict[str, str | bool]] = []
        self._score = 0
        self._score_components: list[dict[str, int | str]] = []
        self._record: ExperimentRecord | None = None
        self._status_message = (
            "Demo gateway ready: 14 synthetic downstream devices; host networking unchanged."
        )
        self._last_report_path = ""
        self._reduced_motion = False
        self._command_palette = False
        self._repository = ExperimentRepository(create_session_factory(database_path))
        saved_groups = self._repository.list_device_groups()
        if saved_groups:
            self._groups = saved_groups
        else:
            for group in self._groups:
                self._repository.save_device_group(group)
        self._selected_group_id = self._groups[0].id if self._groups else ""
        labels = self._repository.device_labels()
        for device in self._devices:
            device.user_label = labels.get(device.id)
        self._history: list[dict[str, object]] = []
        self._load_history()
        if self._repository.active_state():
            self._status_message = (
                "Unfinished experiment metadata detected. Demo Mode owns no host network rules."
            )
        self._add_event(
            EventCategory.SYSTEM, "Safe Demo backend initialized; host network unchanged"
        )

    @Property(QObject, constant=True)
    def events(self) -> QObject:
        return self._events

    @Property(str, notify=pageChanged)
    def page(self) -> str:
        return self._page

    @Property(str, notify=changed)
    def state(self) -> str:
        return self._lifecycle.state.value

    @Property(str, notify=changed)
    def stateLabel(self) -> str:
        labels = {
            ExperimentState.IDLE: "IDLE",
            ExperimentState.PREPARING: "PREPARING",
            ExperimentState.BASELINING: "ESTABLISHING BASELINE",
            ExperimentState.READY: "BASELINE LOCKED",
            ExperimentState.RUNNING: "CHAOS ACTIVE",
            ExperimentState.STOPPING: "REMOVING CHAOS",
            ExperimentState.RECOVERY: "RECOVERY OBSERVATION",
            ExperimentState.COMPLETE: "RECOVERED",
        }
        return labels.get(self._lifecycle.state, self._lifecycle.state.value)

    @Property(str, constant=True)
    def backendName(self) -> str:
        return "Safe Demo"

    @Property(bool, constant=True)
    def isDemoMode(self) -> bool:
        return True

    @Property(bool, constant=True)
    def isArpLabMode(self) -> bool:
        return False

    @Property(str, constant=True)
    def dataModeLabel(self) -> str:
        return "DEMO DATA"

    @Property(str, constant=True)
    def backendSafetyLabel(self) -> str:
        return "No host changes"

    @Property(str, notify=changed)
    def selectedProfile(self) -> str:
        return self._selected_profile

    @Property(str, notify=changed)
    def selectedProfileDescription(self) -> str:
        return PRESET_PROFILES[self._selected_profile].description

    @Property("QStringList", constant=True)
    def profileNames(self) -> list[str]:
        return list(PRESET_PROFILES)

    @Property(str, notify=changed)
    def selectedScope(self) -> str:
        return self._scope.value

    @Property(str, notify=changed)
    def scopeLabel(self) -> str:
        return {
            ChaosScope.ENTIRE_NETWORK: "ENTIRE NETWORK",
            ChaosScope.DEVICE: "DEVICE",
            ChaosScope.DEVICE_GROUP: "DEVICE GROUP",
            ChaosScope.LOCAL_HOST: "LOCAL COMPUTER",
        }[self._scope]

    @Property(str, notify=changed)
    def scopeTargetLabel(self) -> str:
        if self._scope is ChaosScope.ENTIRE_NETWORK:
            return f"{self.affectedDeviceCount} DEVICES"
        if self._scope is ChaosScope.DEVICE:
            return str(self.selectedDevice.get("name", "Unknown Device")).upper()
        if self._scope is ChaosScope.DEVICE_GROUP:
            return f"{self.selectedGroupName.upper()} · {self.affectedDeviceCount} DEVICES"
        return "THIS HOST"

    @Property("QVariantList", constant=True)
    def scopeOptions(self) -> list[dict[str, str]]:
        return [
            {
                "value": ChaosScope.ENTIRE_NETWORK.value,
                "label": "ENTIRE NETWORK",
                "description": "All authorized downstream traffic on the controlled demo path.",
            },
            {
                "value": ChaosScope.DEVICE.value,
                "label": "DEVICE",
                "description": "One selected downstream device.",
            },
            {
                "value": ChaosScope.DEVICE_GROUP.value,
                "label": "DEVICE GROUP",
                "description": "A saved group of downstream devices.",
            },
            {
                "value": ChaosScope.LOCAL_HOST.value,
                "label": "LOCAL COMPUTER",
                "description": "Only the computer running ChaosNet.",
            },
        ]

    @Property(str, constant=True)
    def networkName(self) -> str:
        return "Authorized Demo LAN"

    @Property(str, constant=True)
    def deploymentMode(self) -> str:
        return self._deployment_mode

    @Property(str, constant=True)
    def wanInterface(self) -> str:
        return "DEMO-WAN"

    @Property(str, constant=True)
    def lanInterface(self) -> str:
        return self._interface

    @Property(str, constant=True)
    def downstreamSubnet(self) -> str:
        return "192.0.2.0/24 · documentation range"

    @Property(int, notify=changed)
    def onlineDeviceCount(self) -> int:
        return sum(1 for device in self._devices if device.online)

    @Property(int, notify=changed)
    def affectedDeviceCount(self) -> int:
        return len(self._active_device_ids()) if self._scope is not ChaosScope.LOCAL_HOST else 1

    @Property(int, notify=changed)
    def excludedDeviceCount(self) -> int:
        return len(self._excluded_device_ids)

    @Property(int, notify=changed)
    def severelyDegradedCount(self) -> int:
        return sum(
            1
            for device in self._devices
            if device.id in self._active_device_ids() and (device.health_score or 100) < 40
        )

    @Property(int, notify=changed)
    def networkHealth(self) -> int:
        return self._network_health

    @Property(int, notify=changed)
    def baselineNetworkHealth(self) -> int:
        return self._baseline_network_health

    @Property(int, notify=changed)
    def networkHealthDelta(self) -> int:
        return self._network_health - self._baseline_network_health

    @Property("QVariantList", notify=changed)
    def devices(self) -> list[dict[str, object]]:
        return [self._device_to_view(device) for device in self._devices]

    @Property("QVariantMap", notify=changed)
    def selectedDevice(self) -> dict[str, object]:
        device = self._device_by_id(self._selected_device_id)
        return self._device_to_view(device) if device else {}

    @Property("QVariantList", notify=changed)
    def deviceGroups(self) -> list[dict[str, object]]:
        return [
            {
                "id": group.id,
                "name": group.name,
                "count": len(group.device_ids),
                "deviceIds": list(group.device_ids),
            }
            for group in self._groups
        ]

    @Property(str, notify=changed)
    def selectedGroupName(self) -> str:
        group = next((item for item in self._groups if item.id == self._selected_group_id), None)
        return group.name if group else "Unknown Group"

    @Property("QVariantList", notify=changed)
    def resilienceRanking(self) -> list[dict[str, object]]:
        ranked = rank_device_resilience(self._device_results)
        return [
            {
                "rank": index,
                "name": result.device_name,
                "score": result.recovery_score or 0,
                "recovery": f"{result.recovery_seconds or 0:.1f} s",
            }
            for index, result in enumerate(ranked, start=1)
        ]

    @Property(int, notify=changed)
    def baselineDuration(self) -> int:
        return self._baseline_duration

    @Property(float, notify=changed)
    def baselineProgress(self) -> float:
        if self._lifecycle.state == ExperimentState.READY:
            return 1.0
        return min(1.0, self._phase_elapsed / max(1, self._baseline_duration))

    @Property(str, notify=changed)
    def baselineRemaining(self) -> str:
        remaining = max(0, self._baseline_duration - self._phase_elapsed)
        return f"{remaining:0.1f} seconds remaining"

    @Property(float, notify=changed)
    def latency(self) -> float:
        return self._current.latency_ms or 0

    @Property(float, notify=changed)
    def jitter(self) -> float:
        return self._current.jitter_ms or 0

    @Property(float, notify=changed)
    def loss(self) -> float:
        return self._current.loss_percent or 0

    @Property(float, notify=changed)
    def dns(self) -> float:
        return self._current.dns_ms or 0

    @Property(float, notify=changed)
    def http(self) -> float:
        return self._current.http_ms or 0

    @Property(float, notify=changed)
    def throughput(self) -> float:
        return self._current.throughput_mbps or 0

    @Property(int, notify=changed)
    def connections(self) -> int:
        return self._current.connections or 0

    @Property(int, notify=changed)
    def failures(self) -> int:
        return sum(device.metric.failures for device in self._devices)

    @Property(float, notify=changed)
    def baselineLatency(self) -> float:
        return self._baseline.latency_ms if self._baseline and self._baseline.latency_ms else 11.2

    @Property(float, notify=changed)
    def baselineLoss(self) -> float:
        return self._baseline.loss_percent if self._baseline and self._baseline.loss_percent else 0

    @Property(float, notify=changed)
    def deltaLatency(self) -> float:
        return self.latency - self.baselineLatency

    @Property(str, notify=changed)
    def elapsedText(self) -> str:
        minutes, seconds = divmod(int(self._total_elapsed), 60)
        return f"{minutes:02d}:{seconds:02d}"

    @Property("QVariantList", notify=changed)
    def metricSeries(self) -> list[dict[str, float | str]]:
        return self._series

    @Property("QVariantList", notify=changed)
    def recoverySteps(self) -> list[dict[str, str | bool]]:
        return self._recovery_steps

    @Property(int, notify=changed)
    def recoveryScore(self) -> int:
        return self._score

    @Property("QVariantList", notify=changed)
    def scoreComponents(self) -> list[dict[str, int | str]]:
        return self._score_components

    @Property("QVariantList", notify=changed)
    def historyItems(self) -> list[dict[str, object]]:
        return self._history

    @Property(str, notify=changed)
    def statusMessage(self) -> str:
        return self._status_message

    @Property(str, notify=changed)
    def lastReportPath(self) -> str:
        return self._last_report_path

    @Property(bool, notify=changed)
    def isChaosActive(self) -> bool:
        return self._lifecycle.state in {
            ExperimentState.RUNNING,
            ExperimentState.STOPPING,
            ExperimentState.RECOVERY,
        }

    @Property(bool, notify=changed)
    def canStartChaos(self) -> bool:
        return self._lifecycle.state == ExperimentState.READY

    @Property(bool, notify=changed)
    def reducedMotion(self) -> bool:
        return self._reduced_motion

    @Property(bool, notify=commandPaletteChanged)
    def commandPaletteOpen(self) -> bool:
        return self._command_palette

    @Property("QVariantList", constant=True)
    def capabilityRows(self) -> list[dict[str, str]]:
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
        real_available = {
            "Latency",
            "Packet loss",
            "Jitter",
            "Bandwidth",
            "Blackout",
            "Entire network scope",
            "Device / group scope",
            "Device exclusions",
            "Gateway mode",
            "Bridge mode",
        }
        return [
            {
                "feature": name,
                "demo": "Unavailable" if name == "Bridge mode" else "Available",
                "real": "Config-gated" if name in real_available else "Unavailable",
                "local": "Unavailable",
            }
            for name in names
        ]

    @Slot(str)
    def navigate(self, page: str) -> None:
        allowed = {
            "overview",
            "network",
            "devices",
            "experiment",
            "live",
            "history",
            "reports",
            "settings",
        }
        if page in allowed and self._page != page:
            self._page = page
            self.pageChanged.emit()

    @Slot(str)
    def selectScope(self, value: str) -> None:
        try:
            scope = ChaosScope(value)
        except ValueError:
            return
        self._scope = scope
        self._status_message = f"Chaos scope set to {self.scopeLabel}. Demo enforcement available."
        self.changed.emit()

    @Slot(str)
    def selectDevice(self, device_id: str) -> None:
        if self._device_by_id(device_id):
            self._selected_device_id = device_id
            self.changed.emit()

    @Slot(str)
    def selectGroup(self, group_id: str) -> None:
        if any(group.id == group_id for group in self._groups):
            self._selected_group_id = group_id
            self.changed.emit()

    @Slot(str)
    def createDeviceGroup(self, name: str) -> None:
        clean_name = name.strip()
        if not clean_name or any(
            group.name.casefold() == clean_name.casefold() for group in self._groups
        ):
            return
        group = DeviceGroup(id=f"group-{uuid4().hex[:8]}", name=clean_name)
        self._groups.append(group)
        self._selected_group_id = group.id
        self._repository.save_device_group(group)
        self._status_message = f"Saved device group {clean_name}."
        self.changed.emit()

    @Slot(str, str)
    def renameDeviceGroup(self, group_id: str, name: str) -> None:
        clean_name = name.strip()
        group = next((item for item in self._groups if item.id == group_id), None)
        if not group or not clean_name:
            return
        group.name = clean_name
        self._repository.save_device_group(group)
        self.changed.emit()

    @Slot(str)
    def deleteDeviceGroup(self, group_id: str) -> None:
        group = next((item for item in self._groups if item.id == group_id), None)
        if not group:
            return
        self._groups.remove(group)
        self._repository.delete_device_group(group_id)
        self._selected_group_id = self._groups[0].id if self._groups else ""
        self.changed.emit()

    @Slot(str, str, bool)
    def setDeviceGroupMembership(self, group_id: str, device_id: str, included: bool) -> None:
        group = next((item for item in self._groups if item.id == group_id), None)
        if not group or not self._device_by_id(device_id):
            return
        if included and device_id not in group.device_ids:
            group.device_ids.append(device_id)
        elif not included and device_id in group.device_ids:
            group.device_ids.remove(device_id)
        self._repository.save_device_group(group)
        self.changed.emit()

    @Slot(str)
    def toggleDeviceExclusion(self, device_id: str) -> None:
        if not self._device_by_id(device_id):
            return
        if device_id in self._excluded_device_ids:
            self._excluded_device_ids.remove(device_id)
        else:
            self._excluded_device_ids.add(device_id)
        self._status_message = (
            f"Demo policy updated: {self.affectedDeviceCount} affected, "
            f"{self.excludedDeviceCount} excluded."
        )
        self.changed.emit()

    @Slot(str, str)
    def renameDevice(self, device_id: str, label: str) -> None:
        device = self._device_by_id(device_id)
        if device:
            device.user_label = label.strip() or None
            self._repository.set_device_label(device_id, device.user_label)
            self.changed.emit()

    @Slot(str)
    def selectProfile(self, name: str) -> None:
        if name in PRESET_PROFILES:
            self._selected_profile = name
            self._status_message = f"{name} selected. Conditions are simulated in Demo Mode."
            self.changed.emit()

    @Slot(int)
    def setBaselineDuration(self, seconds: int) -> None:
        self._baseline_duration = max(5, min(60, seconds))
        self.changed.emit()

    @Slot(bool)
    def setReducedMotion(self, enabled: bool) -> None:
        self._reduced_motion = enabled
        self.changed.emit()

    @Slot()
    def beginBaseline(self) -> None:
        if self._lifecycle.state not in {
            ExperimentState.IDLE,
            ExperimentState.COMPLETE,
            ExperimentState.RECOVERY_WARNING,
        }:
            return
        self._events.clear()
        self._series = []
        self._samples = []
        self._recovery_steps = []
        self._score = 0
        self._score_components = []
        self._device_results = []
        self._device_peaks = {}
        self._phase_elapsed = 0
        self._total_elapsed = 0
        self._rng = random.Random(self._seed)
        fresh_metrics = {device.id: device.metric for device in build_demo_devices()}
        for device in self._devices:
            device.metric = fresh_metrics[device.id].model_copy(deep=True)
            device.health_score = calculate_device_health(device.metric, device.metric)
            device.experiment_state = DeviceRecoveryState.NORMAL
        self._network_health = self._calculate_network_health()
        self._lifecycle.transition(ExperimentState.PREPARING)
        self._add_event(
            EventCategory.EXPERIMENT,
            f"Preparing {self._selected_profile} for {self.scopeLabel} in Safe Demo Mode",
        )
        self._lifecycle.transition(ExperimentState.BASELINING)
        self._add_event(EventCategory.NETWORK, "Bounded network and per-device baseline started")
        self._page = "live"
        self.pageChanged.emit()
        self._timer.start()
        self.changed.emit()

    @Slot()
    def startChaos(self) -> None:
        if self._lifecycle.state not in {ExperimentState.READY, ExperimentState.BASELINING}:
            return
        if self._lifecycle.state == ExperimentState.BASELINING:
            self._baseline = calculate_baseline(self._samples) if self._samples else None
            self._lifecycle.transition(ExperimentState.READY)
        self._phase_elapsed = 0
        self._lifecycle.transition(ExperimentState.RUNNING)
        self._record = ExperimentRecord(
            profile_name=self._selected_profile,
            target=self.scopeTargetLabel.title(),
            scope=self._scope,
            target_ids=self._active_device_ids(),
            excluded_target_ids=sorted(self._excluded_device_ids),
            network_id=self._network_id,
            interface=self._interface,
            backend="Safe Demo",
            seed=self._seed,
            baseline=self._baseline,
            detected_devices=len(self._devices),
            affected_devices=self.affectedDeviceCount,
            network_state_before=self._network_snapshot(),
        )
        ownership = OwnedBackendRule(
            experiment_id=self._record.id,
            scope=self._scope,
            interface=self._interface,
            network_id=self._network_id,
            target_ids=self._active_device_ids(),
            excluded_target_ids=sorted(self._excluded_device_ids),
            backend="Safe Demo",
        )
        self._repository.set_active_state(ownership.model_dump_json())
        self._add_event(
            EventCategory.NETWORK,
            f"{self.scopeLabel} chaos activated: {self._selected_profile}",
        )
        self._add_event(
            EventCategory.SYSTEM,
            "DEMO DATA active — no host or downstream traffic is impaired",
        )
        self._timer.start()
        self.changed.emit()

    @Slot()
    def stopAndRecover(self) -> None:
        if self._lifecycle.state != ExperimentState.RUNNING:
            return
        self._lifecycle.transition(ExperimentState.STOPPING)
        self._add_event(EventCategory.RECOVERY, "Demo impairment generator disabled")
        self._repository.set_active_state(None)
        self._lifecycle.transition(ExperimentState.RECOVERY)
        self._phase_elapsed = 0
        self._detector = RecoveryDetector(self._baseline or self._current)
        for device in self._devices:
            if device.id in self._active_device_ids():
                device.experiment_state = DeviceRecoveryState.RECOVERING
        self._recovery_steps = [
            {"name": "Chaos rule removed", "done": True, "time": "0.081 s"},
            {"name": "Upstream reachable", "done": False, "time": "—"},
            {"name": "Gateway reachable", "done": False, "time": "—"},
            {"name": "DNS normal", "done": False, "time": "—"},
            {"name": "HTTP stable", "done": False, "time": "—"},
            {"name": "Network metrics normalized", "done": False, "time": "—"},
            {"name": "All devices stabilized", "done": False, "time": "—"},
        ]
        self.changed.emit()

    @Slot()
    def resetExperiment(self) -> None:
        self._timer.stop()
        if self._lifecycle.state != ExperimentState.IDLE:
            if self._lifecycle.state in {
                ExperimentState.COMPLETE,
                ExperimentState.RECOVERY_WARNING,
                ExperimentState.READY,
            }:
                self._lifecycle.transition(ExperimentState.IDLE)
            else:
                return
        self._page = "overview"
        self.pageChanged.emit()
        self.changed.emit()

    @Slot()
    def replayLast(self) -> None:
        if not self._history:
            self._status_message = "No completed experiment is available to replay."
            self.changed.emit()
            return
        self._selected_profile = str(self._history[0]["profile"])
        self._scope = ChaosScope(str(self._history[0]["scope"]))
        self.beginBaseline()

    @Slot()
    def exportReport(self) -> None:
        if self._record is None or self._lifecycle.state != ExperimentState.COMPLETE:
            self._status_message = "Complete an experiment before exporting a report."
            self.changed.emit()
            return
        outputs = export_reports(self._record, data_directory() / "reports")
        self._last_report_path = str(outputs["html"])
        self._status_message = (
            f"HTML, Markdown, and JSON reports exported to {outputs['html'].parent}"
        )
        self.reportExported.emit(self._last_report_path)
        self.changed.emit()

    @Slot()
    def toggleCommandPalette(self) -> None:
        self._command_palette = not self._command_palette
        self.commandPaletteChanged.emit()

    @Slot()
    def closeCommandPalette(self) -> None:
        if self._command_palette:
            self._command_palette = False
            self.commandPaletteChanged.emit()

    @Slot(str)
    def executeCommand(self, command: str) -> None:
        self.closeCommandPalette()
        actions = {
            "New Experiment": lambda: self.navigate("experiment"),
            "Open Network": lambda: self.navigate("network"),
            "Open Devices": lambda: self.navigate("devices"),
            "Start Baseline": self.beginBaseline,
            "Stop & Recover": self.stopAndRecover,
            "Open History": lambda: self.navigate("history"),
            "Replay Last Experiment": self.replayLast,
            "Export Report": self.exportReport,
            "Open Settings": lambda: self.navigate("settings"),
        }
        action = actions.get(command)
        if action:
            action()

    def _tick(self) -> None:
        self._phase_elapsed += 0.2
        self._total_elapsed += 0.2
        state = self._lifecycle.state
        if state == ExperimentState.BASELINING:
            sample = self._baseline_sample()
            self._samples.append(sample)
            self._set_current(sample, phase="BASELINE")
            self._update_devices_baseline()
            if self._phase_elapsed >= self._baseline_duration:
                self._baseline = calculate_baseline(self._samples)
                self._device_baselines = {
                    device.id: device.metric.model_copy(deep=True) for device in self._devices
                }
                self._baseline_network_health = self._calculate_network_health()
                self._network_health = self._baseline_network_health
                self._lifecycle.transition(ExperimentState.READY)
                self._timer.stop()
                self._add_event(EventCategory.EXPERIMENT, "Baseline locked; experiment armed")
                self._status_message = (
                    "Baseline locked. Deliberate confirmation is required to start chaos."
                )
        elif state == ExperimentState.RUNNING:
            sample = self._chaos_sample()
            self._set_current(sample, phase="CHAOS")
            self._update_devices_chaos()
            self._update_peak(sample)
            self._emit_threshold_events()
            profile = PRESET_PROFILES[self._selected_profile]
            if self._phase_elapsed >= profile.duration_seconds:
                self.stopAndRecover()
        elif state == ExperimentState.RECOVERY:
            sample = self._recovery_sample()
            self._set_current(sample, phase="RECOVERY")
            self._update_devices_recovery()
            self._update_recovery_steps()
        self.changed.emit()

    def _baseline_sample(self) -> MetricSnapshot:
        throughput = sum(device.metric.traffic_mbps or 0 for device in self._devices)
        connections = sum(device.metric.connections or 0 for device in self._devices)
        return MetricSnapshot(
            elapsed_seconds=self._total_elapsed,
            latency_ms=11.2 + self._rng.uniform(-1.2, 1.2),
            jitter_ms=1.4 + self._rng.uniform(-0.35, 0.35),
            loss_percent=max(0, self._rng.uniform(-0.08, 0.12)),
            dns_ms=18.5 + self._rng.uniform(-2.2, 2.2),
            http_ms=73 + self._rng.uniform(-7, 7),
            throughput_mbps=throughput + self._rng.uniform(-2, 2),
            connections=connections + self._rng.choice([-2, -1, 0, 0, 1, 2]),
        )

    def _chaos_sample(self) -> MetricSnapshot:
        profile = PRESET_PROFILES[self._selected_profile]
        impairment = interpolate_profile(profile, self._phase_elapsed)
        baseline = self._baseline or self._current
        wave = math.sin(self._phase_elapsed * 1.7)
        if impairment.blackout:
            latency = 980 + self._rng.uniform(-50, 80)
            loss = 100.0
            dns = 1_000.0
            http = 1_500.0
            throughput = 0.0
            connections = max(0, (baseline.connections or 20) - 12)
        else:
            latency = (
                (baseline.latency_ms or 11)
                + impairment.latency_ms
                + impairment.jitter_ms * wave
                + self._rng.uniform(-2, 2)
            )
            loss = min(
                100,
                max(
                    0,
                    (baseline.loss_percent or 0)
                    + impairment.loss_percent
                    + self._rng.uniform(-0.6, 0.6),
                ),
            )
            dns = (baseline.dns_ms or 18) + impairment.latency_ms * 0.75 + self._rng.uniform(-6, 8)
            http = (
                (baseline.http_ms or 73)
                + impairment.latency_ms * 1.4
                + loss * 4
                + self._rng.uniform(-12, 12)
            )
            throughput = min(
                baseline.throughput_mbps or 42,
                impairment.bandwidth_mbps or (baseline.throughput_mbps or 42),
            ) * self._rng.uniform(0.82, 1.0)
            connections = max(0, (baseline.connections or 24) - round(loss / 4))
        return MetricSnapshot(
            elapsed_seconds=self._total_elapsed,
            latency_ms=max(0, latency),
            jitter_ms=max(0, impairment.jitter_ms + abs(wave) * 3),
            loss_percent=loss,
            dns_ms=max(0, dns),
            http_ms=max(0, http),
            throughput_mbps=max(0, throughput),
            connections=connections,
        )

    def _update_devices_baseline(self) -> None:
        for device in self._devices:
            baseline = self._device_baselines[device.id]
            device.metric.latency_ms = max(
                0.2, (baseline.latency_ms or 4) + self._rng.uniform(-0.25, 0.25)
            )
            device.metric.traffic_mbps = max(
                0, (baseline.traffic_mbps or 0) + self._rng.uniform(-0.08, 0.08)
            )
            device.metric.loss_percent = 0
            device.metric.reachable = True
            device.metric.dns_success = True
            device.metric.probe_success = True
            device.health_score = calculate_device_health(device.metric, baseline)
        self._network_health = self._calculate_network_health()

    def _update_devices_chaos(self) -> None:
        impairment = interpolate_profile(
            PRESET_PROFILES[self._selected_profile], self._phase_elapsed
        )
        active_ids = set(self._active_device_ids())
        for index, device in enumerate(self._devices):
            baseline = self._device_baselines[device.id]
            if device.id not in active_ids:
                device.metric = baseline.model_copy(deep=True)
                device.health_score = calculate_device_health(device.metric, baseline)
                device.experiment_state = DeviceRecoveryState.NORMAL
                continue
            latency_sensitivity, loss_sensitivity = DEMO_SENSITIVITY.get(
                device.id, (0.88 + (index % 4) * 0.07, 0.84 + (index % 5) * 0.06)
            )
            if impairment.blackout:
                latency = 1_000 + index * 13
                loss = 100.0
                traffic = 0.0
                connections = 0
                reachable = False
            else:
                latency = (
                    (baseline.latency_ms or 4)
                    + impairment.latency_ms * latency_sensitivity
                    + abs(math.sin(self._phase_elapsed + index)) * impairment.jitter_ms
                )
                loss = min(100, impairment.loss_percent * loss_sensitivity)
                baseline_traffic = baseline.traffic_mbps or 0
                cap_share = (impairment.bandwidth_mbps or baseline_traffic * len(active_ids)) / max(
                    1, len(active_ids)
                )
                traffic = min(baseline_traffic, cap_share) * max(0, 1 - loss / 100)
                connections = max(0, round((baseline.connections or 0) * max(0.15, 1 - loss / 18)))
                reachable = True
            failures = device.metric.failures
            if loss >= 2 and round(self._phase_elapsed, 1) % 1.0 == 0:
                failures += 1
            device.metric = DeviceMetric(
                latency_ms=latency,
                loss_percent=loss,
                traffic_mbps=traffic,
                connections=connections,
                failures=failures,
                reachable=reachable,
                dns_success=reachable and loss < 12,
                probe_success=reachable and loss < 25,
            )
            device.health_score = calculate_device_health(device.metric, baseline)
            device.experiment_state = DeviceRecoveryState.IMPAIRED
            previous_peak = self._device_peaks.get(device.id)
            if previous_peak is None or (device.metric.latency_ms or 0) > (
                previous_peak.latency_ms or 0
            ):
                self._device_peaks[device.id] = device.metric.model_copy(deep=True)
        self._network_health = self._calculate_network_health()
        self._current.throughput_mbps = sum(
            device.metric.traffic_mbps or 0 for device in self._devices
        )
        self._current.connections = sum(device.metric.connections or 0 for device in self._devices)

    def _update_devices_recovery(self) -> None:
        active_ids = set(self._active_device_ids())
        for device in self._devices:
            baseline = self._device_baselines[device.id]
            if device.id not in active_ids:
                device.metric = baseline.model_copy(deep=True)
                device.health_score = calculate_device_health(device.metric, baseline)
                device.experiment_state = DeviceRecoveryState.NORMAL
                continue
            target = DEMO_RECOVERY_SECONDS[device.id]
            peak = self._device_peaks.get(device.id, device.metric)
            progress = min(1.0, self._phase_elapsed / target)
            eased = 1 - (1 - progress) ** 2

            def recover_value(
                base: float | int | None,
                high: float | int | None,
                progress_factor: float = eased,
            ) -> float:
                base_value = float(base or 0)
                return (
                    float(high or base_value)
                    + (base_value - float(high or base_value)) * progress_factor
                )

            device.metric = DeviceMetric(
                latency_ms=recover_value(baseline.latency_ms, peak.latency_ms),
                loss_percent=max(0, recover_value(baseline.loss_percent, peak.loss_percent)),
                traffic_mbps=max(0, recover_value(baseline.traffic_mbps, peak.traffic_mbps)),
                connections=round(recover_value(baseline.connections, peak.connections)),
                failures=peak.failures,
                reachable=progress >= 0.20,
                dns_success=progress >= 0.45,
                probe_success=progress >= 0.60,
            )
            if progress >= 1:
                device.metric = baseline.model_copy(deep=True)
                device.metric.failures = peak.failures
                device.experiment_state = DeviceRecoveryState.RECOVERED
            elif progress >= 0.68:
                device.experiment_state = DeviceRecoveryState.STABILIZING
            else:
                device.experiment_state = DeviceRecoveryState.RECOVERING
            device.health_score = calculate_device_health(device.metric, baseline)
        self._network_health = self._calculate_network_health()
        self._current.throughput_mbps = sum(
            device.metric.traffic_mbps or 0 for device in self._devices
        )
        self._current.connections = sum(device.metric.connections or 0 for device in self._devices)

    def _recovery_sample(self) -> MetricSnapshot:
        baseline = self._baseline or self._current
        peak = self._peak or self._current
        decay = math.exp(-self._phase_elapsed / 1.25)

        def blend(base: float | None, high: float | None) -> float:
            return (base or 0) + ((high or base or 0) - (base or 0)) * decay

        return MetricSnapshot(
            elapsed_seconds=self._total_elapsed,
            latency_ms=max(
                0, blend(baseline.latency_ms, peak.latency_ms) + self._rng.uniform(-0.5, 0.5)
            ),
            jitter_ms=max(0, blend(baseline.jitter_ms, peak.jitter_ms)),
            loss_percent=max(0, blend(baseline.loss_percent, peak.loss_percent) - 0.1),
            dns_ms=max(0, blend(baseline.dns_ms, peak.dns_ms)),
            http_ms=max(0, blend(baseline.http_ms, peak.http_ms)),
            throughput_mbps=blend(baseline.throughput_mbps, peak.throughput_mbps),
            connections=round(
                blend(float(baseline.connections or 0), float(peak.connections or 0))
            ),
        )

    def _set_current(self, sample: MetricSnapshot, *, phase: str) -> None:
        self._current = sample
        self._series.append(
            {
                "time": sample.elapsed_seconds,
                "latency": sample.latency_ms or 0,
                "loss": sample.loss_percent or 0,
                "phase": phase,
            }
        )
        if len(self._series) > 300:
            self._series = self._series[-300:]

    def _update_peak(self, sample: MetricSnapshot) -> None:
        if self._peak is None or (sample.latency_ms or 0) >= (self._peak.latency_ms or 0):
            self._peak = sample.model_copy(deep=True)

    def _emit_threshold_events(self) -> None:
        whole = round(self._phase_elapsed, 1)
        events = {
            1.0: (EventCategory.NETWORK, "Measured latency moved beyond baseline threshold"),
            2.4: (EventCategory.TCP, "Active connection count changed"),
            4.0: (EventCategory.DNS, "DNS probe latency increased"),
            6.0: (EventCategory.HTTP, "HTTP response time exceeded baseline envelope"),
        }
        if whole in events:
            category, message = events[whole]
            self._add_event(category, message)
        device_events = {
            1.6: ("ps5", "PS5 latency increased beyond its baseline envelope"),
            3.2: ("smart-tv", "Smart TV traffic continuity degraded"),
            5.0: ("phone", "Phone DNS probe response changed"),
        }
        if whole in device_events:
            device_id, message = device_events[whole]
            if device_id in self._active_device_ids():
                self._add_event(
                    EventCategory.DEVICE,
                    message,
                    subject_type="device",
                    subject_id=device_id,
                )

    def _update_recovery_steps(self) -> None:
        if self._detector is None:
            return
        status = self._detector.update(self._current)
        schedule = {
            "Upstream reachable": ("internet", 0.4),
            "Gateway reachable": ("gateway", 0.8),
            "DNS normal": ("dns", 1.2),
            "HTTP stable": ("http", 1.8),
            "Network metrics normalized": ("latency", 2.2),
        }
        changed = False
        for step in self._recovery_steps:
            if step["name"] == "All devices stabilized" and not step["done"]:
                active_devices = [
                    device for device in self._devices if device.id in self._active_device_ids()
                ]
                if all(
                    device.experiment_state is DeviceRecoveryState.RECOVERED
                    for device in active_devices
                ):
                    step["done"] = True
                    step["time"] = f"{self._phase_elapsed:.3f} s"
                    self._add_event(
                        EventCategory.RECOVERY,
                        f"All {len(active_devices)} affected devices stabilized",
                    )
                    changed = True
                continue
            key_and_minimum = schedule.get(str(step["name"]))
            if key_and_minimum and not step["done"]:
                key, minimum = key_and_minimum
                if self._phase_elapsed >= minimum and status[key]:
                    step["done"] = True
                    step["time"] = f"{self._phase_elapsed:.3f} s"
                    self._add_event(
                        EventCategory.RECOVERY, f"{step['name']} after {self._phase_elapsed:.3f} s"
                    )
                    changed = True
        if changed:
            self.changed.emit()
        if self._phase_elapsed >= 3 and all(bool(step["done"]) for step in self._recovery_steps):
            self._complete_experiment()

    def _complete_experiment(self) -> None:
        self._timer.stop()
        self._lifecycle.transition(ExperimentState.COMPLETE)
        baseline = self._baseline or self._current
        residual_latency = 100 * (
            (self._current.latency_ms or 0) / max(0.1, baseline.latency_ms or 1) - 1
        )
        residual_loss = (self._current.loss_percent or 0) - (baseline.loss_percent or 0)
        self._score, components = calculate_recovery_score(
            recovery_seconds=self._phase_elapsed,
            residual_latency_percent=residual_latency,
            residual_loss_percent=residual_loss,
            cleanup_verified=True,
        )
        self._device_results = self._build_device_results()
        if self._device_results:
            average_device_score = round(
                sum(result.recovery_score or 0 for result in self._device_results)
                / len(self._device_results)
            )
            self._score = round(self._score * 0.60 + average_device_score * 0.40)
            components["Device recovery"] = average_device_score
        self._score_components = [
            {"name": key, "value": value} for key, value in components.items()
        ]
        if self._record is None:
            self._record = ExperimentRecord(
                profile_name=self._selected_profile,
                target=self.scopeTargetLabel.title(),
                scope=self._scope,
                target_ids=self._active_device_ids(),
                excluded_target_ids=sorted(self._excluded_device_ids),
                network_id=self._network_id,
                interface=self._interface,
                backend="Safe Demo",
                seed=self._seed,
                detected_devices=len(self._devices),
                affected_devices=self.affectedDeviceCount,
            )
        self._record.completed_at = datetime.now(UTC)
        self._record.baseline = self._baseline
        self._record.peak = self._peak
        self._record.recovered = self._current.model_copy(deep=True)
        self._record.recovery_score = self._score
        self._record.recovery_seconds = self._phase_elapsed
        self._record.cleanup_verified = True
        self._record.device_results = self._device_results
        self._record.network_state_after = self._network_snapshot()
        self._repository.save(self._record)
        self._repository.set_active_state(None)
        self._load_history()
        self._add_event(
            EventCategory.RECOVERY, f"Full stabilization measured at {self._phase_elapsed:.3f} s"
        )
        self._status_message = (
            f"Network recovery verified: {self.affectedDeviceCount} affected devices stabilized; "
            "no real traffic was modified."
        )
        self.changed.emit()

    def _active_device_ids(self) -> list[str]:
        if self._scope is ChaosScope.LOCAL_HOST:
            return []
        if self._scope is ChaosScope.DEVICE:
            candidates = [self._selected_device_id]
        elif self._scope is ChaosScope.DEVICE_GROUP:
            group = next(
                (item for item in self._groups if item.id == self._selected_group_id), None
            )
            candidates = list(group.device_ids) if group else []
        else:
            candidates = [device.id for device in self._devices]
        return [item for item in candidates if item not in self._excluded_device_ids]

    def _device_by_id(self, device_id: str):
        return next((device for device in self._devices if device.id == device_id), None)

    def _network_snapshot(self) -> NetworkStateSnapshot:
        return NetworkStateSnapshot(
            interfaces=["DEMO-WAN", "DEMO-LAN"],
            routing_state="Demo topology; host routing unchanged",
            upstream_gateway="Demo upstream",
            dns_configuration="Synthetic probe configuration",
            backend_owned_rule_ids=[],
            known_downstream_device_ids=[device.id for device in self._devices],
            deployment_mode=DeploymentMode.GATEWAY,
        )

    def _calculate_network_health(self) -> int:
        scores = [
            device.health_score for device in self._devices if device.health_score is not None
        ]
        return round(sum(scores) / len(scores)) if scores else 0

    def _device_to_view(self, device) -> dict[str, object]:
        health = device.health_score
        if health is None:
            health_state = "UNAVAILABLE"
        elif health >= 90:
            health_state = "HEALTHY"
        elif health >= 70:
            health_state = "MILD DEGRADATION"
        elif health >= 40:
            health_state = "DEGRADED"
        else:
            health_state = "SEVERE"
        baseline = self._device_baselines.get(device.id, device.metric)
        recovery_seconds = (
            DEMO_RECOVERY_SECONDS.get(device.id, 0)
            if device.experiment_state is DeviceRecoveryState.RECOVERED
            else 0
        )
        return {
            "id": device.id,
            "name": device.display_name,
            "detectedName": device.detected_name or "Unknown",
            "ip": device.ip,
            "mac": device.mac or "Unknown",
            "vendor": device.vendor or "Unknown",
            "online": device.online,
            "status": "ONLINE" if device.online else "OFFLINE",
            "traffic": device.metric.traffic_mbps or 0,
            "trafficText": f"{device.metric.traffic_mbps or 0:.1f} Mbps",
            "totalTransferred": device.total_transferred_mb,
            "connections": device.metric.connections or 0,
            "health": health if health is not None else -1,
            "healthState": health_state,
            "latency": device.metric.latency_ms or 0,
            "baselineLatency": baseline.latency_ms or 0,
            "loss": device.metric.loss_percent or 0,
            "failures": device.metric.failures,
            "recoveryState": device.experiment_state.value,
            "recoverySeconds": recovery_seconds,
            "recoveryText": f"{recovery_seconds:.1f} s" if recovery_seconds else "—",
            "excluded": device.id in self._excluded_device_ids,
            "affected": device.id in self._active_device_ids(),
            "observedImpact": (
                "Connection continuity and probe health changed"
                if device.experiment_state is DeviceRecoveryState.IMPAIRED
                else "No measured degradation"
            ),
        }

    def _build_device_results(self) -> list[DeviceExperimentResult]:
        results: list[DeviceExperimentResult] = []
        for device_id in self._active_device_ids():
            device = self._device_by_id(device_id)
            if device is None:
                continue
            peak = self._device_peaks.get(device_id)
            result = DeviceExperimentResult(
                device_id=device.id,
                device_name=device.display_name,
                ip=device.ip,
                baseline=self._device_baselines[device.id],
                peak=peak,
                recovered=device.metric.model_copy(deep=True),
                recovery_seconds=DEMO_RECOVERY_SECONDS[device.id],
                connection_interruptions=peak.failures if peak else 0,
            )
            result.recovery_score = calculate_device_recovery_score(result)
            results.append(result)
        return results

    def _load_history(self) -> None:
        self._history = [
            {
                "id": record.id,
                "profile": record.profile_name,
                "scope": record.scope.value,
                "scopeLabel": record.scope.value.replace("_", " ").upper(),
                "target": record.target,
                "devices": record.affected_devices,
                "score": record.recovery_score or 0,
                "duration": f"{record.recovery_seconds or 0:.1f}s recovery",
                "date": record.started_at.astimezone().strftime("%d %b · %H:%M"),
                "demo": record.demo_data,
            }
            for record in self._repository.list_recent()
        ]

    def _add_event(
        self,
        category: EventCategory,
        message: str,
        *,
        subject_type: str = "experiment",
        subject_id: str | None = None,
    ) -> None:
        self._events.append(
            TimelineEvent(
                category=category,
                message=message,
                subject_type=subject_type,
                subject_id=subject_id,
            )
        )
        self.eventsChanged.emit()
