from __future__ import annotations

import ctypes
import ipaddress
import os
import re
import socket
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from importlib.util import find_spec
from pathlib import Path

import psutil

_DEFAULT_ROUTE = re.compile(
    r"^\s*0\.0\.0\.0\s+0\.0\.0\.0\s+(?P<gateway>\d+(?:\.\d+){3})"
    r"\s+(?P<interface>\d+(?:\.\d+){3})\s+(?P<metric>\d+)\s*$"
)
_ARP_INTERFACE = re.compile(r"^\s*Interface:\s+(?P<address>\d+(?:\.\d+){3})\s+---")
_ARP_ENTRY = re.compile(
    r"^\s*(?P<address>\d+(?:\.\d+){3})\s+"
    r"(?P<mac>(?:[0-9a-fA-F]{2}[-:]){5}[0-9a-fA-F]{2})\s+"
    r"(?P<kind>\S+)\s*$"
)
_MAX_DISCOVERY_WORKERS = 32
_DISCOVERY_TIMEOUT_MS = 140


@dataclass(frozen=True)
class ObservedWindowsDevice:
    ipv4: str
    mac: str
    kind: str = "dynamic"
    hostname: str = ""


@dataclass(frozen=True)
class WindowsNetworkInventory:
    ready: bool
    message: str
    interface: str = ""
    interface_index: int = 0
    ipv4: str = ""
    mac: str = ""
    gateway_ipv4: str = ""
    gateway_mac: str = ""
    subnet: str = ""
    devices: tuple[ObservedWindowsDevice, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class WindowsPrerequisites:
    scapy_ready: bool
    npcap_ready: bool
    administrator: bool
    legacy_winpcap: bool = False
    npcap_message: str = ""


def discover_windows_network() -> WindowsNetworkInventory:
    """Read the active route/cache and resolve names only for already-observed peers."""
    if os.name != "nt":
        return WindowsNetworkInventory(
            False, "Windows network discovery is only available on Windows."
        )
    try:
        route_text = _run_text(["route", "print", "-4"])
        routes = parse_default_routes(route_text)
        if not routes:
            return WindowsNetworkInventory(False, "No active IPv4 default route was found.")
        addresses = psutil.net_if_addrs()
        stats = psutil.net_if_stats()
        candidates: dict[str, tuple[str, str, str, int]] = {}
        for interface, rows in addresses.items():
            ipv4 = next((row for row in rows if row.family == socket.AF_INET), None)
            mac = next(
                (
                    row
                    for row in rows
                    if row.family
                    in {
                        getattr(psutil, "AF_LINK", object()),
                        getattr(socket, "AF_PACKET", object()),
                    }
                ),
                None,
            )
            if not ipv4 or not ipv4.netmask or not mac or not stats.get(interface, None):
                continue
            if not stats[interface].isup:
                continue
            candidates[ipv4.address] = (
                interface,
                ipv4.netmask,
                normalize_mac(mac.address),
                _interface_index(interface),
            )
        selected = next((route for route in routes if route[1] in candidates), None)
        if selected is None:
            return WindowsNetworkInventory(
                False, "The default route does not match an active Windows network adapter."
            )
        gateway, local_ipv4, _metric = selected
        interface, netmask, local_mac, interface_index = candidates[local_ipv4]
        network = ipaddress.ip_network(f"{local_ipv4}/{netmask}", strict=False)
        if not network.is_private:
            return WindowsNetworkInventory(
                False,
                "The active adapter is not on a private IPv4 network.",
                interface=interface,
                interface_index=interface_index,
                ipv4=local_ipv4,
                mac=local_mac,
                gateway_ipv4=gateway,
                subnet=str(network),
            )
        if network.prefixlen < 24 or network.prefixlen > 29:
            return WindowsNetworkInventory(
                False,
                "The active subnet must be bounded between /24 and /29 for this lab.",
                interface=interface,
                interface_index=interface_index,
                ipv4=local_ipv4,
                mac=local_mac,
                gateway_ipv4=gateway,
                subnet=str(network),
            )
        populate_windows_neighbor_cache(network, local_ipv4)
        neighbors = parse_arp_table(_run_text(["arp", "-a"]), local_ipv4)
        gateway_mac = next((device.mac for device in neighbors if device.ipv4 == gateway), "")
        devices = tuple(
            device
            for device in neighbors
            if ipaddress.ip_address(device.ipv4) in network
            and device.ipv4 not in {local_ipv4, str(network.broadcast_address)}
        )
        devices = resolve_observed_device_names(devices, gateway)
        if not local_mac:
            return WindowsNetworkInventory(False, "The active adapter MAC address is unavailable.")
        if not gateway_mac:
            return WindowsNetworkInventory(
                False,
                "The gateway has not appeared in the Windows neighbor cache yet. Use Refresh.",
                interface=interface,
                interface_index=interface_index,
                ipv4=local_ipv4,
                mac=local_mac,
                gateway_ipv4=gateway,
                subnet=str(network),
                devices=devices,
            )
        discovered_device_count = sum(1 for device in devices if device.ipv4 != gateway)
        return WindowsNetworkInventory(
            True,
            f"Active discovery found {discovered_device_count} device(s) on {interface}.",
            interface=interface,
            interface_index=interface_index,
            ipv4=local_ipv4,
            mac=local_mac,
            gateway_ipv4=gateway,
            gateway_mac=gateway_mac,
            subnet=str(network),
            devices=devices,
        )
    except (OSError, RuntimeError, ValueError) as error:
        return WindowsNetworkInventory(False, f"Windows network discovery failed: {error}")


def windows_prerequisites() -> WindowsPrerequisites:
    system_root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    npcap_ready = any(
        path.exists()
        for path in (
            system_root / "System32" / "Npcap" / "wpcap.dll",
            system_root / "System32" / "Npcap" / "Packet.dll",
        )
    )
    legacy_winpcap = bool(
        not npcap_ready
        and (system_root / "System32" / "wpcap.dll").exists()
        and (system_root / "System32" / "Packet.dll").exists()
    )
    administrator = bool(os.name == "nt" and ctypes.windll.shell32.IsUserAnAdmin())
    if npcap_ready:
        npcap_message = "Npcap packet capture driver detected."
    elif legacy_winpcap:
        npcap_message = "Legacy WinPcap is installed, but the real relay requires current Npcap."
    else:
        npcap_message = "Npcap is not installed."
    return WindowsPrerequisites(
        scapy_ready=find_spec("scapy") is not None,
        npcap_ready=npcap_ready,
        administrator=administrator,
        legacy_winpcap=legacy_winpcap,
        npcap_message=npcap_message,
    )


def parse_default_routes(text: str) -> list[tuple[str, str, int]]:
    routes = []
    for line in text.splitlines():
        match = _DEFAULT_ROUTE.match(line)
        if match:
            routes.append(
                (
                    match.group("gateway"),
                    match.group("interface"),
                    int(match.group("metric")),
                )
            )
    return sorted(routes, key=lambda item: item[2])


def parse_arp_table(text: str, interface_ipv4: str) -> tuple[ObservedWindowsDevice, ...]:
    current_interface = ""
    devices: dict[str, ObservedWindowsDevice] = {}
    for line in text.splitlines():
        interface_match = _ARP_INTERFACE.match(line)
        if interface_match:
            current_interface = interface_match.group("address")
            continue
        if current_interface != interface_ipv4:
            continue
        entry_match = _ARP_ENTRY.match(line)
        if not entry_match:
            continue
        address = ipaddress.ip_address(entry_match.group("address"))
        mac = normalize_mac(entry_match.group("mac"))
        if address.version != 4 or address.is_multicast or not is_unicast_mac(mac):
            continue
        devices[str(address)] = ObservedWindowsDevice(
            ipv4=str(address), mac=mac, kind=entry_match.group("kind").lower()
        )
    return tuple(devices[address] for address in sorted(devices, key=ipaddress.ip_address))


def bounded_subnet_hosts(network: ipaddress.IPv4Network, local_ipv4: str) -> tuple[str, ...]:
    """Return the exact host addresses allowed by the already-validated lab subnet."""
    if network.prefixlen < 24 or network.prefixlen > 29 or not network.is_private:
        raise ValueError("active discovery is limited to one private /24 through /29 subnet")
    return tuple(str(address) for address in network.hosts() if str(address) != local_ipv4)


def populate_windows_neighbor_cache(network: ipaddress.IPv4Network, local_ipv4: str) -> None:
    """Boundedly touch every local host so Windows learns responding peers by ARP."""
    if os.name != "nt":
        return
    addresses = bounded_subnet_hosts(network, local_ipv4)
    with ThreadPoolExecutor(
        max_workers=min(_MAX_DISCOVERY_WORKERS, len(addresses)),
        thread_name_prefix="ChaosNet-Neighbor-Discovery",
    ) as executor:
        tuple(executor.map(_touch_local_neighbor, addresses))


def _touch_local_neighbor(ipv4: str) -> None:
    try:
        subprocess.run(
            ["ping.exe", "-n", "1", "-w", str(_DISCOVERY_TIMEOUT_MS), ipv4],
            check=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=1,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired):
        return


def resolve_observed_device_names(
    devices: tuple[ObservedWindowsDevice, ...], gateway_ipv4: str
) -> tuple[ObservedWindowsDevice, ...]:
    """Resolve only already-observed peers with bounded parallel Windows queries."""
    if not devices or os.name != "nt":
        return devices
    with ThreadPoolExecutor(
        max_workers=min(8, len(devices)), thread_name_prefix="ChaosNet-Device-Names"
    ) as executor:
        names = list(
            executor.map(
                lambda device: (
                    "Default gateway"
                    if device.ipv4 == gateway_ipv4
                    else _resolve_windows_name(device.ipv4)
                ),
                devices,
            )
        )
    return tuple(
        ObservedWindowsDevice(
            ipv4=device.ipv4,
            mac=device.mac,
            kind=device.kind,
            hostname=name,
        )
        for device, name in zip(devices, names, strict=True)
    )


def parse_ping_device_name(text: str, ipv4: str) -> str:
    for line in text.splitlines():
        if f"[{ipv4}]" not in line:
            continue
        prefix = line.split(f"[{ipv4}]", 1)[0].strip()
        parts = prefix.split(maxsplit=1)
        if len(parts) == 2:
            candidate = parts[1].strip().rstrip(".")
            if candidate and candidate != ipv4:
                return candidate[:80]
    return ""


def normalize_mac(value: str) -> str:
    return value.strip().replace("-", ":").lower()


def is_unicast_mac(value: str) -> bool:
    try:
        first = int(value.split(":", 1)[0], 16)
    except (ValueError, IndexError):
        return False
    return value != "00:00:00:00:00:00" and not first & 1


def _resolve_windows_name(ipv4: str) -> str:
    try:
        completed = subprocess.run(
            ["ping.exe", "-a", "-n", "1", "-w", "250", ipv4],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=1.5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return parse_ping_device_name(completed.stdout, ipv4)


def _run_text(command: list[str]) -> str:
    completed = subprocess.run(
        command,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=5,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return completed.stdout


def _interface_index(interface: str) -> int:
    try:
        return socket.if_nametoindex(interface)
    except OSError:
        return 0
