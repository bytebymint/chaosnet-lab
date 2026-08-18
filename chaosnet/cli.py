from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from uuid import uuid4

import psutil

from chaosnet.backends.linux_tc import (
    AUTHORIZATION_ACKNOWLEDGEMENT,
    LinuxTcBackend,
    LinuxTcConfig,
    LinuxTcOwnedState,
)
from chaosnet.backends.windows_arp_lab import (
    WindowsArpLabBackend,
    WindowsArpLabConfig,
    WindowsArpLabOwnedState,
)
from chaosnet.backends.windows_divert import WindowsDivertConfig, WindowsDivertOwnedState
from chaosnet.experiments.profiles import PRESET_PROFILES
from chaosnet.models.network import ChaosPolicy, ChaosScope
from chaosnet.storage.database import create_session_factory
from chaosnet.storage.repositories import ExperimentRepository


def recover_main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Inspect ChaosNet-owned backend state and perform conservative recovery"
    )
    parser.add_argument("command", nargs="?", choices=["status", "recover"], default="status")
    parser.add_argument(
        "--config",
        type=Path,
        help="explicit Linux or Windows gateway/bridge JSON configuration",
    )
    args = parser.parse_args(argv)
    try:
        config = _load_backend_config(args.config) if args.config else None
    except Exception as error:
        print(f"Configuration invalid: {error}")
        return 2
    repository = ExperimentRepository(
        create_session_factory(config.state_database_path if config else None)
    )
    active = repository.active_state()
    if not active:
        print("ChaosNet has no recorded active backend state.")
        return 0
    if args.command == "status":
        payload = json.loads(active)
        print(f"Experiment: {payload.get('experiment_id', payload.get('id', 'unknown'))}")
        print(f"Scope: {str(payload.get('scope', 'unknown')).upper()}")
        print(f"Backend: {payload.get('backend', 'unknown')}")
        print(f"Interface: {payload.get('interface') or 'Unknown'}")
        if payload.get("state_type") == "linux_tc":
            state = LinuxTcOwnedState.model_validate(payload)
            print(f"Mode: {state.mode.value.upper()}")
            print(
                "Ingress interfaces: "
                + ", ".join(item.ingress_interface for item in state.attachments)
            )
            print("Owned IFBs: " + ", ".join(item.ifb_interface for item in state.attachments))
        elif payload.get("state_type") == "windows_divert":
            state = WindowsDivertOwnedState.model_validate(payload)
            print(f"Mode: {state.mode.value.upper()}")
            print(f"Owning process: {state.process_id}")
        elif payload.get("state_type") == "windows_arp_lab":
            state = WindowsArpLabOwnedState.model_validate(payload)
            print("Mode: ISOLATED ARP LAB")
            print(f"Owning process: {state.process_id}")
        print("Backend recovery must be performed by the owning, verified backend.")
        return 2
    payload = json.loads(active)
    if payload.get("state_type") == "linux_tc":
        if not isinstance(config, LinuxTcConfig):
            print("Recovery refused: --config is required for Linux tc ownership validation.")
            return 2
        backend = LinuxTcBackend(config, state_store=repository.set_active_state)
        try:
            backend.validate_recovery_host()
            recovered = backend.recover_serialized_state(active)
        except Exception as error:
            print(f"Recovery refused or failed: {error}")
            return 3
        if not recovered:
            print("Recovery incomplete: one or more owned tc/IFB objects remain.")
            return 3
        print("ChaosNet-owned tc filters and IFB devices were removed and verified.")
        return 0
    if payload.get("state_type") == "windows_divert":
        if not isinstance(config, WindowsDivertConfig):
            print("Recovery refused: the matching Windows --config is required.")
            return 2
        state = WindowsDivertOwnedState.model_validate(payload)
        if psutil.pid_exists(state.process_id):
            try:
                process = psutil.Process(state.process_id)
                same_process = process.is_running() and process.status() != psutil.STATUS_ZOMBIE
            except (psutil.NoSuchProcess, psutil.ZombieProcess):
                same_process = False
            except psutil.AccessDenied:
                same_process = True
            if same_process:
                print(
                    "Recovery refused: the owning ChaosNet process is still running. "
                    "Use Stop & Recover or close that exact process first."
                )
                return 3
        repository.set_active_state(None)
        print(
            "Stale Windows ownership metadata cleared. The dead process's WinDivert handle "
            "was already closed by Windows; no broad network settings were changed."
        )
        return 0
    if payload.get("state_type") == "windows_arp_lab":
        if not isinstance(config, WindowsArpLabConfig):
            print("Recovery refused: the matching isolated ARP lab --config is required.")
            return 2
        state = WindowsArpLabOwnedState.model_validate(payload)
        if _process_is_alive(state.process_id):
            print(
                "Recovery refused: the owning ChaosNet process is still running. "
                "Use Stop & Recover or close that exact process first."
            )
            return 3
        try:
            WindowsArpLabBackend(config, state_store=repository.set_active_state).restore_only()
        except Exception as error:
            print(f"Corrective ARP recovery failed: {error}")
            return 3
        repository.set_active_state(None)
        print("Corrective allowlisted ARP replies sent and stale ownership metadata cleared.")
        return 0
    print("Safe Demo Mode owns no host network rules.")
    repository.set_active_state(None)
    print("Stale Demo Mode metadata cleared. No operating-system network settings were changed.")
    return 0


def _load_backend_config(path: Path):
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("isolated_lab") is True and "victims" in payload:
        return WindowsArpLabConfig.model_validate(payload)
    if "windivert_dll_path" in payload:
        return WindowsDivertConfig.model_validate(payload)
    return LinuxTcConfig.model_validate(payload)


def _process_is_alive(process_id: int) -> bool:
    if not psutil.pid_exists(process_id):
        return False
    try:
        process = psutil.Process(process_id)
        return process.is_running() and process.status() != psutil.STATUS_ZOMBIE
    except (psutil.NoSuchProcess, psutil.ZombieProcess):
        return False
    except psutil.AccessDenied:
        return True


def real_main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run an explicitly authorized Linux gateway/bridge impairment"
    )
    parser.add_argument("command", choices=["validate", "run"])
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--profile", choices=sorted(PRESET_PROFILES), default="Bad Wi-Fi")
    parser.add_argument(
        "--scope",
        choices=[
            ChaosScope.ENTIRE_NETWORK.value,
            ChaosScope.DEVICE.value,
            ChaosScope.DEVICE_GROUP.value,
        ],
        default=ChaosScope.ENTIRE_NETWORK.value,
    )
    parser.add_argument("--target", action="append", default=[], help="configured device ID")
    parser.add_argument("--exclude", action="append", default=[], help="configured device ID")
    parser.add_argument(
        "--yes",
        action="store_true",
        help="confirm this run can disrupt the explicitly authorized downstream network",
    )
    args = parser.parse_args(argv)
    try:
        config = LinuxTcConfig.from_json_file(args.config)
    except Exception as error:
        print(f"Configuration invalid: {error}")
        return 2
    backend = LinuxTcBackend(config)
    try:
        backend.validate_ready()
    except Exception as error:
        print(f"Real backend unavailable: {error}")
        return 2
    print(f"Network: {config.network_id}")
    print(f"Mode: {config.mode.value.upper()}")
    print(f"Upstream ingress: {config.upstream_interface}")
    print(f"Downstream ingress: {config.downstream_interface}")
    print(f"Authorized subnets: {', '.join(config.downstream_subnets)}")
    print(f"Protected addresses: {', '.join(config.protected_addresses) or 'None'}")
    if args.command == "validate":
        print("Configuration and read-only host checks passed. No impairment was applied.")
        return 0
    if not args.yes:
        print("Activation refused: pass --yes after reviewing the resolved path above.")
        return 2
    if config.authorization_acknowledgement != AUTHORIZATION_ACKNOWLEDGEMENT:
        print("Activation refused: authorization acknowledgement is invalid.")
        return 2
    scope = ChaosScope(args.scope)
    if scope in {ChaosScope.DEVICE, ChaosScope.DEVICE_GROUP} and not args.target:
        print("Activation refused: device and group scopes require at least one --target ID.")
        return 2
    unknown = (set(args.target) | set(args.exclude)) - set(config.device_addresses)
    if unknown:
        print(f"Activation refused: unknown configured device IDs: {', '.join(sorted(unknown))}")
        return 2
    state_database = Path(config.state_database_path)
    state_database.parent.mkdir(parents=True, exist_ok=True)
    repository = ExperimentRepository(create_session_factory(state_database))
    if repository.active_state():
        print("Activation refused: ChaosNet already records owned active backend state.")
        print(
            "Inspect it with `chaosnet-recover status --config ...` before starting another experiment."
        )
        return 2
    backend = LinuxTcBackend(config, state_store=repository.set_active_state)
    policy = ChaosPolicy(
        experiment_id=f"CN-{uuid4().hex[:8].upper()}",
        scope=scope,
        network_id=config.network_id,
        target_ids=args.target,
        excluded_target_ids=args.exclude,
    )
    profile = PRESET_PROFILES[args.profile]
    try:
        return asyncio.run(_run_real_profile(backend, profile, policy))
    except KeyboardInterrupt:
        print("Interrupted. Cleanup was requested before exit.")
        return 130
    except Exception as error:
        print(f"Real experiment failed: {error}")
        return 3


async def _run_real_profile(backend, profile, policy) -> int:
    applied = False
    try:
        await backend.apply(profile, policy)
        applied = True
        print(f"Experiment {policy.experiment_id} active. Press Ctrl+C to stop and recover.")
        elapsed = 0.0
        interval = backend.config.update_interval_seconds
        while elapsed < profile.duration_seconds:
            await asyncio.sleep(interval)
            elapsed = min(profile.duration_seconds, elapsed + interval)
            await backend.update(profile, elapsed)
        print("Profile complete; removing owned impairment objects.")
    finally:
        if applied:
            await backend.remove()
    if not await backend.verify_removed():
        print("Cleanup verification failed. Run chaosnet-recover immediately.")
        return 3
    print("Owned tc filters and IFB devices removed and verified.")
    return 0
