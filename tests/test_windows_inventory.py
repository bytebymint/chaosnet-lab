from __future__ import annotations

import ipaddress
from pathlib import Path
from unittest.mock import patch

import pytest

from chaosnet.backends.windows_inventory import (
    ObservedWindowsDevice,
    WindowsNetworkInventory,
    WindowsPrerequisites,
    bounded_subnet_hosts,
    parse_arp_table,
    parse_default_routes,
    parse_ping_device_name,
)
from chaosnet.ui.windows_bridge import WindowsLabController


def _inventory() -> WindowsNetworkInventory:
    return WindowsNetworkInventory(
        ready=True,
        message="Active private network detected on Ethernet Lab.",
        interface="Ethernet Lab",
        interface_index=12,
        ipv4="192.168.50.2",
        mac="02:00:00:00:00:02",
        gateway_ipv4="192.168.50.1",
        gateway_mac="02:00:00:00:00:01",
        subnet="192.168.50.0/24",
        devices=(
            ObservedWindowsDevice("192.168.50.1", "02:00:00:00:00:01"),
            ObservedWindowsDevice("192.168.50.10", "02:00:00:00:00:10", hostname="living-room-tv"),
        ),
    )


def test_windows_route_and_neighbor_parsers_are_interface_scoped():
    routes = parse_default_routes(
        """
          0.0.0.0          0.0.0.0     192.168.50.1     192.168.50.2     35
          0.0.0.0          0.0.0.0        10.0.0.1        10.0.0.2    250
        """
    )
    assert routes[0] == ("192.168.50.1", "192.168.50.2", 35)

    devices = parse_arp_table(
        """
Interface: 10.0.0.2 --- 0x4
  10.0.0.8             02-00-00-00-00-08     dynamic
Interface: 192.168.50.2 --- 0xc
  192.168.50.1         02-00-00-00-00-01     dynamic
  192.168.50.10        02-00-00-00-00-10     dynamic
  224.0.0.22           01-00-5e-00-00-16     static
        """,
        "192.168.50.2",
    )
    assert [(device.ipv4, device.mac) for device in devices] == [
        ("192.168.50.1", "02:00:00:00:00:01"),
        ("192.168.50.10", "02:00:00:00:00:10"),
    ]


def test_windows_ping_name_parser_extracts_bounded_hostname():
    output = "Pinging living-room-tv [192.168.50.10] with 32 bytes of data:"
    assert parse_ping_device_name(output, "192.168.50.10") == "living-room-tv"
    assert parse_ping_device_name("Pinging 192.168.50.10 with 32 bytes", "192.168.50.10") == ""


def test_active_discovery_is_limited_to_the_validated_local_subnet():
    hosts = bounded_subnet_hosts(ipaddress.ip_network("192.168.50.0/29"), "192.168.50.2")
    assert hosts == (
        "192.168.50.1",
        "192.168.50.3",
        "192.168.50.4",
        "192.168.50.5",
        "192.168.50.6",
    )
    with pytest.raises(ValueError, match="limited"):
        bounded_subnet_hosts(ipaddress.ip_network("10.0.0.0/8"), "10.0.0.2")


class _GeneratedConfigSink:
    def __init__(self) -> None:
        self.text = ""

    def __truediv__(self, _name: str):
        return self

    def write_text(self, text: str, *, encoding: str) -> None:
        assert encoding == "utf-8"
        self.text = text


def test_ui_setup_builds_exact_real_target_config():
    inventory = _inventory()
    ready = WindowsPrerequisites(True, True, True)
    controller = WindowsLabController(
        database_path=":memory:",
        inventory_provider=lambda: inventory,
        prerequisite_provider=lambda: ready,
    )
    controller._setup_state_path = Path.cwd() / "test-ui-state.db"
    setup = controller.setup_controller
    assert setup is not None
    assert setup.networkReady
    assert len(setup.devices) == 2
    assert setup.devices[0]["protected"] is True

    setup.toggleTarget("192.168.50.1")
    assert setup.selectedCount == 0
    setup.toggleTarget("192.168.50.10")
    setup.setAuthorization(True)
    setup.setMaxDuration(120)
    assert setup.canContinue

    output = _GeneratedConfigSink()
    with patch("chaosnet.ui.windows_bridge.data_directory", return_value=output):
        setup.configure()
    assert controller.page == "overview"
    assert controller.devices[0]["ip"] == "192.168.50.10"
    assert controller.devices[0]["name"] == "living-room-tv"
    assert controller.devices[0]["mac"] == "02:00:00:00:00:10"
    assert controller.devices[0]["online"] is True
    assert controller._config.max_duration_seconds == 120
    assert controller._config.device_names == {"device-192-168-50-10": "living-room-tv"}
    assert list(controller._config.victims) == ["device-192-168-50-10"]
    assert "device-192-168-50-10" in output.text
    controller.shutdown()
