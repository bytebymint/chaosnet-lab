import asyncio
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

import chaosnet.backends.linux_tc as linux_tc
from chaosnet.backends.linux_tc import (
    AUTHORIZATION_ACKNOWLEDGEMENT,
    CommandResult,
    LinuxTcApplyError,
    LinuxTcBackend,
    LinuxTcConfig,
    LinuxTcConfigurationError,
    LinuxTcError,
)
from chaosnet.experiments.profiles import PRESET_PROFILES
from chaosnet.models.network import ChaosPolicy, ChaosScope, DeploymentMode


class FakeTcRunner:
    def __init__(self, *, fail_fragment: tuple[str, ...] | None = None) -> None:
        self.commands: list[tuple[str, ...]] = []
        self.links = {"wan0", "lan0"}
        self.clsact: set[str] = set()
        self.filters: dict[str, set[tuple[str, int]]] = {"wan0": set(), "lan0": set()}
        self.fail_fragment = fail_fragment
        self.failed_once = False

    def run(self, arguments, *, check=True):
        command = tuple(arguments)
        self.commands.append(command)
        if (
            self.fail_fragment
            and not self.failed_once
            and all(fragment in command for fragment in self.fail_fragment)
        ):
            self.failed_once = True
            result = CommandResult(2, stderr="injected failure")
            if check:
                raise LinuxTcError("injected failure")
            return result

        if command[:4] == ("ip", "link", "show", "dev"):
            exists = command[4] in self.links
            return CommandResult(0 if exists else 1, stderr="not found" if not exists else "")
        if command[:5] == ("ip", "-j", "link", "show", "dev"):
            interface = command[5]
            payload = [{"ifname": interface, "flags": ["UP", "LOWER_UP"]}]
            return CommandResult(0, json.dumps(payload))
        if len(command) >= 6 and command[:2] == ("ip", "-j") and command[3] == "route":
            return CommandResult(
                0,
                json.dumps(
                    [
                        {"dst": "default", "dev": "wan0"},
                        {"dst": "192.0.2.0/24", "dev": "lan0"},
                    ]
                ),
            )
        if command[:4] == ("bridge", "-j", "link", "show"):
            return CommandResult(0, json.dumps([{"ifname": command[-1], "master": "br0"}]))
        if command[:3] == ("sysctl", "-n", "net.ipv4.ip_forward"):
            return CommandResult(0, "1\n")
        if command[:3] == ("ip", "link", "add"):
            self.links.add(command[3])
            return CommandResult(0)
        if command[:3] == ("ip", "link", "delete"):
            if command[3] not in self.links:
                return CommandResult(1, stderr="not found")
            self.links.remove(command[3])
            return CommandResult(0)
        if command[:4] == ("tc", "-j", "qdisc", "show"):
            interface = command[-1]
            payload = [{"kind": "clsact"}] if interface in self.clsact else []
            return CommandResult(0, json.dumps(payload))
        if command[:4] == ("tc", "-j", "filter", "show"):
            interface = command[5]
            payload = [
                {"protocol": protocol, "pref": pref}
                for protocol, pref in self.filters.get(interface, set())
            ]
            return CommandResult(0, json.dumps(payload))
        if command[:3] == ("tc", "qdisc", "add") and command[-1] == "clsact":
            self.clsact.add(command[4])
            return CommandResult(0)
        if command[:3] == ("tc", "qdisc", "del") and command[-1] == "clsact":
            self.clsact.discard(command[4])
            return CommandResult(0)
        if command[:3] == ("tc", "filter", "add"):
            interface = command[4]
            protocol = command[command.index("protocol") + 1]
            preference = int(command[command.index("pref") + 1])
            self.filters.setdefault(interface, set()).add((protocol, preference))
            return CommandResult(0)
        if command[:3] == ("tc", "filter", "del"):
            interface = command[4]
            protocol = command[command.index("protocol") + 1]
            preference = int(command[command.index("pref") + 1])
            self.filters.setdefault(interface, set()).discard((protocol, preference))
            return CommandResult(0)
        return CommandResult(0)


def _config(**updates) -> LinuxTcConfig:
    values = {
        "enabled": True,
        "authorization_acknowledgement": AUTHORIZATION_ACKNOWLEDGEMENT,
        "network_id": "authorized-lab",
        "mode": DeploymentMode.GATEWAY,
        "upstream_interface": "wan0",
        "downstream_interface": "lan0",
        "downstream_subnets": ["192.0.2.0/24"],
        "protected_addresses": ["192.0.2.2"],
        "device_addresses": {"phone": "192.0.2.10", "camera": "192.0.2.11"},
    }
    values.update(updates)
    return LinuxTcConfig(**values)


def _policy(scope=ChaosScope.ENTIRE_NETWORK) -> ChaosPolicy:
    return ChaosPolicy(
        experiment_id="CN-REAL01",
        scope=scope,
        network_id="authorized-lab",
        target_ids=[] if scope is ChaosScope.ENTIRE_NETWORK else ["phone"],
        excluded_target_ids=["camera"],
    )


def test_real_configuration_fails_closed_without_control_plane_protection():
    with pytest.raises(ValidationError, match="protect at least one management address"):
        _config(protected_addresses=[])
    with pytest.raises(ValidationError, match="unsafe downstream subnet"):
        _config(downstream_subnets=["0.0.0.0/0"])
    with pytest.raises(ValidationError, match="outside the authorized downstream subnets"):
        _config(protected_addresses=["198.51.100.2"])
    with pytest.raises(ValidationError, match="bridge_name"):
        _config(mode=DeploymentMode.BRIDGE)


def test_shipped_gateway_and_bridge_examples_parse_but_are_disabled():
    for name in ("linux-gateway.example.json", "linux-bridge.example.json"):
        config = LinuxTcConfig.from_json_file(Path("config") / name)
        assert config.enabled is False
        assert config.authorization_acknowledgement == ""


def test_read_only_gateway_and_bridge_topology_validation(monkeypatch):
    monkeypatch.setattr(linux_tc.platform, "system", lambda: "Linux")
    monkeypatch.setattr(linux_tc.os, "geteuid", lambda: 0, raising=False)
    monkeypatch.setattr(linux_tc.shutil, "which", lambda _name: "/usr/bin/tool")

    gateway = LinuxTcBackend(_config(), runner=FakeTcRunner())
    gateway.validate_ready()

    bridge = LinuxTcBackend(
        _config(mode=DeploymentMode.BRIDGE, bridge_name="br0"), runner=FakeTcRunner()
    )
    bridge.validate_ready()


def test_policy_cannot_escape_authorized_downstream_subnets():
    async def scenario():
        backend = LinuxTcBackend(_config(), runner=FakeTcRunner(), validate_host=False)
        policy = _policy(ChaosScope.DEVICE)
        policy.target_ids = []
        policy.target_addresses = ["198.51.100.9"]
        with pytest.raises(LinuxTcConfigurationError, match="authorized downstream"):
            await backend.apply(PRESET_PROFILES["Bad Wi-Fi"], policy)

    asyncio.run(scenario())


def test_entire_network_apply_update_and_remove_own_only_ifb_and_filters():
    async def scenario():
        runner = FakeTcRunner()
        stored: list[str | None] = []
        backend = LinuxTcBackend(
            _config(), runner=runner, state_store=stored.append, validate_host=False
        )
        profile = PRESET_PROFILES["Unstable Home Network"]
        await backend.apply(profile, _policy())

        assert backend.active_state is not None
        assert len(backend.active_state.attachments) == 2
        assert len(runner.links - {"wan0", "lan0"}) == 2
        assert all(runner.filters[interface] for interface in ("wan0", "lan0"))
        command_text = "\n".join(" ".join(command) for command in runner.commands)
        assert "192.0.2.2 action pass" in command_text
        assert "192.0.2.0/24 action mirred" in command_text
        assert "flower skip_hw" in command_text
        assert not any(
            tool in command_text for tool in ("nft ", "iptables ", "route ", "arp ", "modprobe ")
        )

        await backend.update(profile, 30)
        assert any(command[:3] == ("tc", "qdisc", "replace") for command in runner.commands)
        await backend.remove()

        assert runner.links == {"wan0", "lan0"}
        assert not runner.filters["wan0"] and not runner.filters["lan0"]
        assert stored[-1] is None
        assert await backend.verify_removed()

    asyncio.run(scenario())


@pytest.mark.parametrize("scope", [ChaosScope.DEVICE, ChaosScope.DEVICE_GROUP])
def test_device_and_group_scopes_resolve_only_configured_addresses(scope):
    async def scenario():
        runner = FakeTcRunner()
        backend = LinuxTcBackend(_config(), runner=runner, validate_host=False)
        await backend.apply(PRESET_PROFILES["Bad Wi-Fi"], _policy(scope))
        command_text = "\n".join(" ".join(command) for command in runner.commands)
        assert "192.0.2.10/32 action mirred" in command_text
        assert "192.0.2.0/24 action mirred" not in command_text
        await backend.remove()

    asyncio.run(scenario())


def test_partial_apply_failure_rolls_back_every_recorded_owned_object():
    async def scenario():
        runner = FakeTcRunner(fail_fragment=("filter", "add"))
        stored: list[str | None] = []
        backend = LinuxTcBackend(
            _config(), runner=runner, state_store=stored.append, validate_host=False
        )
        with pytest.raises(LinuxTcApplyError, match="rolled back"):
            await backend.apply(PRESET_PROFILES["Bad Wi-Fi"], _policy())
        assert runner.links == {"wan0", "lan0"}
        assert stored[-1] is None

    asyncio.run(scenario())


def test_cleanup_preserves_preexisting_clsact_and_unrelated_filters():
    async def scenario():
        runner = FakeTcRunner()
        runner.clsact.update({"wan0", "lan0"})
        runner.filters["wan0"].add(("ip", 100))
        runner.filters["lan0"].add(("ip", 101))
        backend = LinuxTcBackend(_config(), runner=runner, validate_host=False)
        await backend.apply(PRESET_PROFILES["Bad Wi-Fi"], _policy())
        await backend.remove()

        assert runner.clsact == {"wan0", "lan0"}
        assert runner.filters["wan0"] == {("ip", 100)}
        assert runner.filters["lan0"] == {("ip", 101)}

    asyncio.run(scenario())


def test_serialized_crash_state_can_be_recovered_by_fresh_backend():
    async def scenario():
        runner = FakeTcRunner()
        stored: list[str | None] = []
        backend = LinuxTcBackend(
            _config(), runner=runner, state_store=stored.append, validate_host=False
        )
        await backend.apply(PRESET_PROFILES["Bad Wi-Fi"], _policy())
        payload = next(value for value in reversed(stored) if value is not None)

        recovery = LinuxTcBackend(
            _config(), runner=runner, state_store=stored.append, validate_host=False
        )
        assert recovery.recover_serialized_state(payload)
        assert runner.links == {"wan0", "lan0"}
        assert stored[-1] is None

    asyncio.run(scenario())


def test_crash_recovery_refuses_state_from_a_different_configured_path():
    async def scenario():
        runner = FakeTcRunner()
        stored: list[str | None] = []
        backend = LinuxTcBackend(
            _config(), runner=runner, state_store=stored.append, validate_host=False
        )
        await backend.apply(PRESET_PROFILES["Bad Wi-Fi"], _policy())
        payload = next(value for value in reversed(stored) if value is not None)
        mismatched = LinuxTcBackend(
            _config(network_id="different-network"), runner=runner, validate_host=False
        )
        with pytest.raises(LinuxTcConfigurationError, match="does not match"):
            mismatched.recover_serialized_state(payload)
        await backend.remove()

    asyncio.run(scenario())
