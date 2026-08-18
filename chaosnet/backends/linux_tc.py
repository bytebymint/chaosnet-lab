from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import platform
import re
import shutil
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Literal, Protocol

from pydantic import BaseModel, Field, field_validator, model_validator

from chaosnet.backends.base import BackendCapabilities, ChaosBackend
from chaosnet.experiments.profiles import interpolate_profile
from chaosnet.models.experiment import ChaosProfile, Impairment
from chaosnet.models.network import ChaosPolicy, ChaosScope, DeploymentMode

AUTHORIZATION_ACKNOWLEDGEMENT = "I_AM_AUTHORIZED_TO_IMPAIR_THIS_NETWORK"
_INTERFACE_PATTERN = re.compile(r"^[A-Za-z0-9_.:-]{1,15}$")


class LinuxTcError(RuntimeError):
    """Base error for fail-closed Linux traffic-control operations."""


class LinuxTcConfigurationError(LinuxTcError):
    """Raised when an explicitly authorized topology is not safely configured."""


class LinuxTcApplyError(LinuxTcError):
    """Raised when a partial apply has been conservatively rolled back."""


class LinuxTcCleanupError(LinuxTcError):
    """Raised when one or more owned objects could not be removed or verified."""


class LinuxTcConfig(BaseModel):
    enabled: bool = False
    authorization_acknowledgement: str = ""
    network_id: str = Field(min_length=1, max_length=80)
    mode: DeploymentMode
    bridge_name: str | None = None
    upstream_interface: str
    downstream_interface: str
    downstream_subnets: list[str] = Field(min_length=1)
    protected_addresses: list[str] = Field(default_factory=list)
    allow_unprotected_control_plane: bool = False
    device_addresses: dict[str, str] = Field(default_factory=dict)
    state_database_path: str = "/var/lib/chaosnet/chaosnet.db"
    update_interval_seconds: float = Field(default=1.0, ge=0.5, le=10)

    @field_validator("upstream_interface", "downstream_interface", "bridge_name")
    @classmethod
    def validate_interface(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not _INTERFACE_PATTERN.fullmatch(value):
            raise ValueError("interface names must be 1-15 safe Linux interface characters")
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
    def validate_protected_addresses(cls, values: list[str]) -> list[str]:
        return [str(ipaddress.ip_address(value)) for value in values]

    @field_validator("device_addresses")
    @classmethod
    def validate_device_addresses(cls, values: dict[str, str]) -> dict[str, str]:
        return {device_id: str(ipaddress.ip_address(value)) for device_id, value in values.items()}

    @model_validator(mode="after")
    def validate_topology(self) -> LinuxTcConfig:
        if self.mode not in {DeploymentMode.GATEWAY, DeploymentMode.BRIDGE}:
            raise ValueError("the Linux tc backend supports only gateway or bridge mode")
        if self.upstream_interface == self.downstream_interface:
            raise ValueError("upstream and downstream interfaces must be distinct")
        if self.mode is DeploymentMode.BRIDGE and not self.bridge_name:
            raise ValueError("bridge mode requires the explicitly configured bridge_name")
        if not self.protected_addresses and not self.allow_unprotected_control_plane:
            raise ValueError(
                "protect at least one management address or explicitly allow an unprotected control plane"
            )
        networks = [ipaddress.ip_network(value) for value in self.downstream_subnets]
        for address in [*self.protected_addresses, *self.device_addresses.values()]:
            parsed = ipaddress.ip_address(address)
            if not any(parsed in network for network in networks):
                raise ValueError(f"address {address} is outside the authorized downstream subnets")
        return self

    @field_validator("state_database_path")
    @classmethod
    def validate_state_database_path(cls, value: str) -> str:
        if not Path(value).is_absolute() and not PurePosixPath(value).is_absolute():
            raise ValueError("state_database_path must be absolute")
        return value

    @classmethod
    def from_json_file(cls, path: Path | str) -> LinuxTcConfig:
        return cls.model_validate_json(Path(path).read_text(encoding="utf-8"))


@dataclass(frozen=True, slots=True)
class CommandResult:
    returncode: int
    stdout: str = ""
    stderr: str = ""


class CommandRunner(Protocol):
    def run(self, arguments: Sequence[str], *, check: bool = True) -> CommandResult: ...


class SubprocessCommandRunner:
    """Argument-vector-only runner; commands never pass through a shell."""

    def run(self, arguments: Sequence[str], *, check: bool = True) -> CommandResult:
        completed = subprocess.run(
            list(arguments),
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
            shell=False,
        )
        result = CommandResult(completed.returncode, completed.stdout, completed.stderr)
        if check and result.returncode != 0:
            detail = result.stderr.strip() or result.stdout.strip() or "unknown command failure"
            raise LinuxTcError(f"{' '.join(arguments[:4])}: {detail}")
        return result


class TcFilterOwnership(BaseModel):
    interface: str
    protocol: Literal["ip", "ipv6"]
    preference: int = Field(ge=1, le=65_535)


class TcAttachmentOwnership(BaseModel):
    ingress_interface: str
    ifb_interface: str
    created_clsact: bool = False
    filters: list[TcFilterOwnership] = Field(default_factory=list)

    @field_validator("ingress_interface", "ifb_interface")
    @classmethod
    def validate_owned_interface(cls, value: str) -> str:
        if not _INTERFACE_PATTERN.fullmatch(value):
            raise ValueError("owned state contains an invalid interface name")
        return value


class LinuxTcOwnedState(BaseModel):
    state_type: Literal["linux_tc"] = "linux_tc"
    experiment_id: str
    scope: ChaosScope
    backend: str = "Linux tc/netem"
    network_id: str
    mode: DeploymentMode
    attachments: list[TcAttachmentOwnership] = Field(default_factory=list)


class LinuxTcBackend(ChaosBackend):
    """Real Linux gateway/bridge impairment on explicitly configured ingress paths.

    Selected traffic is redirected into uniquely owned IFB devices, so ChaosNet does not
    replace an interface's existing root queue discipline. It never configures routes,
    bridges, forwarding, ARP, DNS, or firewall state.
    """

    name = "Linux tc/netem"

    def __init__(
        self,
        config: LinuxTcConfig,
        *,
        runner: CommandRunner | None = None,
        state_store: Callable[[str | None], None] | None = None,
        validate_host: bool = True,
    ) -> None:
        self.config = config
        self.runner = runner or SubprocessCommandRunner()
        self.state_store = state_store
        self.validate_host = validate_host
        self.active_state: LinuxTcOwnedState | None = None
        self.profile: ChaosProfile | None = None
        self.policy: ChaosPolicy | None = None
        self._last_update_bucket = -1

    async def capabilities(self) -> BackendCapabilities:
        available = self.config.enabled and self._authorization_valid()
        return BackendCapabilities(
            latency=available,
            loss=available,
            jitter=available,
            bandwidth=available,
            blackout=available,
            local_scope=False,
            device_scope=available and bool(self.config.device_addresses),
            group_scope=available and bool(self.config.device_addresses),
            network_scope=available,
            exclusions=available,
            gateway_mode=available and self.config.mode is DeploymentMode.GATEWAY,
            bridge_mode=available and self.config.mode is DeploymentMode.BRIDGE,
        )

    def validate_ready(self) -> None:
        """Perform all read-only host and topology checks used before an apply."""
        self._validate_environment()

    def validate_recovery_host(self) -> None:
        """Check only prerequisites needed to remove recorded owned objects."""
        if not self.validate_host:
            return
        if platform.system() != "Linux":
            raise LinuxTcConfigurationError("Linux tc recovery is available only on Linux")
        if not hasattr(os, "geteuid") or os.geteuid() != 0:
            raise LinuxTcConfigurationError("root privileges are required for Linux tc recovery")
        for executable in ("tc", "ip"):
            if shutil.which(executable) is None:
                raise LinuxTcConfigurationError(
                    f"required recovery executable is unavailable: {executable}"
                )

    async def apply(self, profile: ChaosProfile, policy: ChaosPolicy | None = None) -> None:
        if policy is None:
            raise LinuxTcConfigurationError("real network impairment requires an explicit policy")
        if self.active_state is not None:
            raise LinuxTcConfigurationError("this backend already owns an active experiment")
        self._validate_policy(policy)
        self._validate_environment()
        experiment_id = policy.experiment_id or "CN-UNTRACKED"
        state = LinuxTcOwnedState(
            experiment_id=experiment_id,
            scope=policy.scope,
            network_id=self.config.network_id,
            mode=self.config.mode,
        )
        self.active_state = state
        self.profile = profile.model_copy(deep=True)
        self.policy = policy.model_copy(deep=True)
        self._persist_state()
        try:
            directions = [
                ("down", self.config.upstream_interface, "dst_ip"),
                ("up", self.config.downstream_interface, "src_ip"),
            ]
            for ordinal, (direction, interface, match_field) in enumerate(directions):
                self._create_attachment(
                    state,
                    direction=direction,
                    ingress_interface=interface,
                    match_field=match_field,
                    ordinal=ordinal,
                    impairment=interpolate_profile(profile, 0),
                    policy=policy,
                )
        except Exception as error:
            try:
                self._remove_state(state, best_effort=True)
            finally:
                self.active_state = None
                self.profile = None
                self.policy = None
                self._persist_state()
            raise LinuxTcApplyError(f"real impairment was rolled back: {error}") from error

    async def update(self, profile: ChaosProfile, elapsed_seconds: float) -> None:
        if self.active_state is None:
            raise LinuxTcError("no active Linux tc experiment")
        bucket = int(elapsed_seconds / self.config.update_interval_seconds)
        if bucket == self._last_update_bucket:
            return
        impairment = interpolate_profile(profile, elapsed_seconds)
        for attachment in self.active_state.attachments:
            self.runner.run(self._netem_command("replace", attachment.ifb_interface, impairment))
        self.profile = profile.model_copy(deep=True)
        self._last_update_bucket = bucket

    async def remove(self) -> None:
        if self.active_state is None:
            return
        state = self.active_state
        failures = self._remove_state(state, best_effort=True)
        if failures or not self._verify_state_removed(state):
            self._persist_state()
            raise LinuxTcCleanupError(
                "owned Linux tc objects remain; run `chaosnet-recover recover --config ...`"
            )
        self.active_state = None
        self.profile = None
        self.policy = None
        self._last_update_bucket = -1
        self._persist_state()

    async def verify_removed(self) -> bool:
        return self.active_state is None or self._verify_state_removed(self.active_state)

    def recover_serialized_state(self, payload: str) -> bool:
        state = LinuxTcOwnedState.model_validate_json(payload)
        self._validate_recovery_ownership(state)
        failures = self._remove_state(state, best_effort=True)
        removed = not failures and self._verify_state_removed(state)
        if removed and self.state_store:
            self.state_store(None)
        return removed

    def _validate_recovery_ownership(self, state: LinuxTcOwnedState) -> None:
        if state.network_id != self.config.network_id or state.mode is not self.config.mode:
            raise LinuxTcConfigurationError(
                "recorded ownership does not match the supplied network configuration"
            )
        expected = {
            self.config.upstream_interface: self._ifb_name(state.experiment_id, "down"),
            self.config.downstream_interface: self._ifb_name(state.experiment_id, "up"),
        }
        if any(
            expected.get(attachment.ingress_interface) != attachment.ifb_interface
            for attachment in state.attachments
        ):
            raise LinuxTcConfigurationError(
                "recorded interface or IFB ownership does not match this experiment"
            )

    def _authorization_valid(self) -> bool:
        return self.config.authorization_acknowledgement == AUTHORIZATION_ACKNOWLEDGEMENT

    def _validate_environment(self) -> None:
        if not self.config.enabled:
            raise LinuxTcConfigurationError("real backend is disabled in its configuration")
        if not self._authorization_valid():
            raise LinuxTcConfigurationError(
                "the explicit network authorization acknowledgement is missing"
            )
        if not self.validate_host:
            return
        if platform.system() != "Linux":
            raise LinuxTcConfigurationError("Linux tc/netem is available only on Linux")
        if not hasattr(os, "geteuid") or os.geteuid() != 0:
            raise LinuxTcConfigurationError(
                "root privileges are required for Linux traffic control"
            )
        executables = ["tc", "ip"]
        if self.config.mode is DeploymentMode.GATEWAY:
            executables.append("sysctl")
        else:
            executables.append("bridge")
        for executable in executables:
            if shutil.which(executable) is None:
                raise LinuxTcConfigurationError(f"required executable is unavailable: {executable}")
        for interface in (self.config.upstream_interface, self.config.downstream_interface):
            result = self.runner.run(["ip", "-j", "link", "show", "dev", interface])
            links = _load_json_list(result.stdout)
            if not links or "UP" not in links[0].get("flags", []):
                raise LinuxTcConfigurationError(f"configured interface is not up: {interface}")
        if self.config.mode is DeploymentMode.GATEWAY:
            networks = [ipaddress.ip_network(value) for value in self.config.downstream_subnets]
            for version, sysctl_name in (
                (4, "net.ipv4.ip_forward"),
                (6, "net.ipv6.conf.all.forwarding"),
            ):
                family_networks = [network for network in networks if network.version == version]
                if not family_networks:
                    continue
                forwarding = self.runner.run(["sysctl", "-n", sysctl_name])
                if forwarding.stdout.strip() != "1":
                    raise LinuxTcConfigurationError(
                        f"gateway mode requires preconfigured IPv{version} forwarding; "
                        "ChaosNet will not enable it"
                    )
                routes = _load_json_list(
                    self.runner.run(
                        ["ip", "-j", f"-{version}", "route", "show", "table", "main"]
                    ).stdout
                )
                if not any(
                    route.get("dst") == "default"
                    and route.get("dev") == self.config.upstream_interface
                    for route in routes
                ):
                    raise LinuxTcConfigurationError(
                        f"the configured upstream interface does not own the IPv{version} default route"
                    )
                for network in family_networks:
                    subnet = str(network)
                    if not any(
                        route.get("dst") == subnet
                        and route.get("dev") == self.config.downstream_interface
                        for route in routes
                    ):
                        raise LinuxTcConfigurationError(
                            "authorized subnet is not routed through the downstream interface: "
                            f"{subnet}"
                        )
        else:
            bridge_links = []
            for interface in (self.config.upstream_interface, self.config.downstream_interface):
                bridge_links.extend(
                    _load_json_list(
                        self.runner.run(["bridge", "-j", "link", "show", "dev", interface]).stdout
                    )
                )
            if len(bridge_links) != 2 or any(
                link.get("master") != self.config.bridge_name for link in bridge_links
            ):
                raise LinuxTcConfigurationError(
                    "both configured bridge ports must already belong to bridge_name"
                )

    def _validate_policy(self, policy: ChaosPolicy) -> None:
        if policy.scope is ChaosScope.LOCAL_HOST:
            raise LinuxTcConfigurationError(
                "the gateway/bridge backend cannot target local-host scope"
            )
        if policy.network_id and policy.network_id != self.config.network_id:
            raise LinuxTcConfigurationError("policy network does not match the configured network")
        target_addresses = self._resolve_addresses(policy.target_ids, policy.target_addresses)
        excluded_addresses = self._resolve_addresses(
            policy.excluded_target_ids, policy.excluded_addresses
        )
        authorized_networks = [
            ipaddress.ip_network(value) for value in self.config.downstream_subnets
        ]
        for address in [*target_addresses, *excluded_addresses]:
            parsed = ipaddress.ip_address(address)
            if not any(parsed in network for network in authorized_networks):
                raise LinuxTcConfigurationError(
                    f"policy address is outside the authorized downstream subnets: {address}"
                )
        if policy.scope in {ChaosScope.DEVICE, ChaosScope.DEVICE_GROUP} and not target_addresses:
            raise LinuxTcConfigurationError(
                "device and group policies require resolvable addresses"
            )
        overlap = set(target_addresses) & set(excluded_addresses)
        if overlap:
            raise LinuxTcConfigurationError(
                f"target addresses cannot be excluded: {sorted(overlap)}"
            )

    def _create_attachment(
        self,
        state: LinuxTcOwnedState,
        *,
        direction: str,
        ingress_interface: str,
        match_field: str,
        ordinal: int,
        impairment: Impairment,
        policy: ChaosPolicy,
    ) -> TcAttachmentOwnership:
        ifb_interface = self._ifb_name(state.experiment_id, direction)
        if (
            self.runner.run(["ip", "link", "show", "dev", ifb_interface], check=False).returncode
            == 0
        ):
            raise LinuxTcConfigurationError(f"reserved IFB already exists: {ifb_interface}")
        attachment = TcAttachmentOwnership(
            ingress_interface=ingress_interface,
            ifb_interface=ifb_interface,
        )
        state.attachments.append(attachment)
        self._persist_state()
        self.runner.run(["ip", "link", "add", ifb_interface, "type", "ifb"])
        self.runner.run(["ip", "link", "set", "dev", ifb_interface, "up"])
        self.runner.run(self._netem_command("add", ifb_interface, impairment))
        qdiscs = _load_json_list(
            self.runner.run(["tc", "-j", "qdisc", "show", "dev", ingress_interface]).stdout
        )
        has_clsact = any(item.get("kind") in {"clsact", "ingress"} for item in qdiscs)
        if not has_clsact:
            attachment.created_clsact = True
            self._persist_state()
            self.runner.run(["tc", "qdisc", "add", "dev", ingress_interface, "clsact"])
        existing_preferences = self._existing_filter_preferences(ingress_interface)
        preference = self._preference_base(state.experiment_id, ordinal)
        filter_specs = self._filter_specs(policy, match_field)
        for protocol, field, address, action in filter_specs:
            while preference in existing_preferences:
                preference += 1
            if preference > 65_535:
                raise LinuxTcConfigurationError("unable to allocate an owned tc filter preference")
            arguments = [
                "tc",
                "filter",
                "add",
                "dev",
                ingress_interface,
                "ingress",
                "protocol",
                protocol,
                "pref",
                str(preference),
                "flower",
                "skip_hw",
                field,
                address,
                "action",
            ]
            if action == "pass":
                arguments.append("pass")
            else:
                arguments.extend(["mirred", "egress", "redirect", "dev", ifb_interface])
            owned_filter = TcFilterOwnership(
                interface=ingress_interface,
                protocol=protocol,
                preference=preference,
            )
            attachment.filters.append(owned_filter)
            self._persist_state()
            self.runner.run(arguments)
            existing_preferences.add(preference)
            preference += 1
        return attachment

    def _filter_specs(
        self, policy: ChaosPolicy, match_field: str
    ) -> list[tuple[Literal["ip", "ipv6"], str, str, Literal["pass", "redirect"]]]:
        specs: list[tuple[Literal["ip", "ipv6"], str, str, Literal["pass", "redirect"]]] = []
        protected = set(self.config.protected_addresses)
        protected.update(
            self._resolve_addresses(policy.excluded_target_ids, policy.excluded_addresses)
        )
        for address in sorted(protected):
            protocol: Literal["ip", "ipv6"] = (
                "ip" if ipaddress.ip_address(address).version == 4 else "ipv6"
            )
            specs.append((protocol, match_field, address, "pass"))
        if policy.scope is ChaosScope.ENTIRE_NETWORK:
            candidates = self.config.downstream_subnets
        else:
            candidates = self._resolve_addresses(policy.target_ids, policy.target_addresses)
        for address in candidates:
            parsed = ipaddress.ip_network(address, strict=False)
            protocol = "ip" if parsed.version == 4 else "ipv6"
            specs.append((protocol, match_field, str(parsed), "redirect"))
        return specs

    def _resolve_addresses(self, ids: list[str], explicit: list[str]) -> list[str]:
        resolved = [str(ipaddress.ip_address(value)) for value in explicit]
        for device_id in ids:
            address = self.config.device_addresses.get(device_id)
            if address and address not in resolved:
                resolved.append(address)
        return resolved

    def _netem_command(
        self, operation: Literal["add", "replace"], ifb_interface: str, impairment: Impairment
    ) -> list[str]:
        latency = max(0.0, impairment.latency_ms)
        jitter = max(0.0, impairment.jitter_ms)
        loss = 100.0 if impairment.blackout else max(0.0, impairment.loss_percent)
        arguments = [
            "tc",
            "qdisc",
            operation,
            "dev",
            ifb_interface,
            "root",
            "handle",
            "1:",
            "netem",
            "limit",
            "1000",
            "delay",
            f"{latency:.3f}ms",
        ]
        if jitter:
            arguments.append(f"{jitter:.3f}ms")
        arguments.extend(["loss", "random", f"{loss:.4f}%"])
        if impairment.bandwidth_mbps is not None:
            arguments.extend(["rate", f"{impairment.bandwidth_mbps:.3f}mbit"])
        return arguments

    def _remove_state(self, state: LinuxTcOwnedState, *, best_effort: bool) -> list[str]:
        failures: list[str] = []
        for attachment in reversed(state.attachments):
            for owned_filter in reversed(attachment.filters):
                result = self.runner.run(
                    [
                        "tc",
                        "filter",
                        "del",
                        "dev",
                        owned_filter.interface,
                        "ingress",
                        "protocol",
                        owned_filter.protocol,
                        "pref",
                        str(owned_filter.preference),
                    ],
                    check=False,
                )
                if result.returncode != 0 and not _missing_object(result):
                    failures.append(f"filter {owned_filter.interface}/{owned_filter.preference}")
            self.runner.run(
                ["tc", "qdisc", "del", "dev", attachment.ifb_interface, "root", "handle", "1:"],
                check=False,
            )
            self.runner.run(
                ["ip", "link", "set", "dev", attachment.ifb_interface, "down"], check=False
            )
            result = self.runner.run(
                ["ip", "link", "delete", attachment.ifb_interface, "type", "ifb"],
                check=False,
            )
            if result.returncode != 0 and not _missing_object(result):
                failures.append(f"IFB {attachment.ifb_interface}")
            if attachment.created_clsact and not self._filter_entries(attachment.ingress_interface):
                self.runner.run(
                    ["tc", "qdisc", "del", "dev", attachment.ingress_interface, "clsact"],
                    check=False,
                )
        if failures and not best_effort:
            raise LinuxTcCleanupError(", ".join(failures))
        return failures

    def _verify_state_removed(self, state: LinuxTcOwnedState) -> bool:
        for attachment in state.attachments:
            if (
                self.runner.run(
                    ["ip", "link", "show", "dev", attachment.ifb_interface], check=False
                ).returncode
                == 0
            ):
                return False
            existing = self._existing_filter_preferences(attachment.ingress_interface)
            if any(item.preference in existing for item in attachment.filters):
                return False
        return True

    def _existing_filter_preferences(self, interface: str) -> set[int]:
        entries = self._filter_entries(interface)
        return {
            int(item["pref"])
            for item in entries
            if isinstance(item.get("pref"), int | str) and str(item["pref"]).isdigit()
        }

    def _filter_entries(self, interface: str) -> list[dict[str, object]]:
        result = self.runner.run(
            ["tc", "-j", "filter", "show", "dev", interface, "ingress"], check=False
        )
        return _load_json_list(result.stdout) if result.returncode == 0 else []

    def _persist_state(self) -> None:
        if self.state_store:
            self.state_store(self.active_state.model_dump_json() if self.active_state else None)

    @staticmethod
    def _ifb_name(experiment_id: str, direction: str) -> str:
        digest = hashlib.sha256(f"{experiment_id}:{direction}".encode()).hexdigest()[:8]
        return f"cn{direction[0]}{digest}"[:15]

    @staticmethod
    def _preference_base(experiment_id: str, ordinal: int) -> int:
        digest = hashlib.sha256(f"{experiment_id}:{ordinal}".encode()).digest()
        return 40_000 + int.from_bytes(digest[:2], "big") % 10_000


def _load_json_list(payload: str) -> list[dict[str, object]]:
    if not payload.strip():
        return []
    try:
        value = json.loads(payload)
    except json.JSONDecodeError as error:
        raise LinuxTcError("iproute2 returned invalid JSON") from error
    if not isinstance(value, list):
        raise LinuxTcError("iproute2 JSON response was not a list")
    return [item for item in value if isinstance(item, dict)]


def _missing_object(result: CommandResult) -> bool:
    detail = f"{result.stdout}\n{result.stderr}".lower()
    return any(fragment in detail for fragment in ("cannot find", "no such", "not found"))
