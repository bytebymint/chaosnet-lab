# ChaosNet ⚡

**Break the connection. Watch what fails. Restore it. Measure the recovery.**

ChaosNet is a whole-network chaos engineering and recovery laboratory for explicitly authorized, controlled network paths.

> One experiment. Three phases. **BASELINE → CHAOS → RECOVERY**

![ChaosNet interface concept](docs/chaosnet-overview.svg)

## Current release

This repository contains a runnable PySide6/QML interface with a complete **Safe Demo** workflow and controlled real backends:

- strict persisted experiment lifecycle;
- baseline capture, live synthetic observation, measured recovery thresholds, and a non-arbitrary recovery score;
- deterministic seeded profiles and replay;
- bounded event timeline and live latency chart;
- local SQLite history;
- HTML, Markdown, and JSON reports;
- cleanup verification and conservative stale-state handling;
- responsive desktop layout, keyboard command deck, focus states, and reduced-motion setting;
- mock-safe tests that never disrupt network traffic.
- an Entire Network-first scope model, plus device, saved group, and legacy local-host scopes;
- a 14-device synthetic downstream inventory, network map, persistent labels and groups;
- per-device health, impact, recovery state, recovery score, and resilience ranking;
- policy-based targeting with reliable exclusions and explicit backend capability gates;
- incremental database migration that keeps older experiments readable as `LOCAL_HOST`.

All synthetic metrics are visibly labeled **DEMO DATA**. On Windows, the default launch opens the real in-app network and target setup; it makes no network change until the operator explicitly begins the baseline. The legacy two-adapter Windows mode applies forwarded-packet impairment with WinDivert, while Linux uses `tc`/`netem`. See the [Windows ARP lab guide](docs/windows-arp-lab.md), [Windows gateway guide](docs/windows-real-backend.md), and [Linux guide](docs/linux-real-backend.md).

## What ChaosNet is—and is not

ChaosNet is an engineering laboratory for experiments performed on systems the operator owns or is authorized to test. It is not a stealth tool, traffic-interception toolkit, persistence mechanism, credential collector, exploit framework, or automatic LAN-hijacking utility.

The Linux backend implements reversible, ownership-scoped impairment for an already configured gateway or bridge. The Windows single-adapter path uses visible, consent-gated ARP redirection only for the exact private-network devices selected in the UI; it is not a stealth, persistence, or automatic subnet-hijacking mechanism.

## Run it

Requirements: Python 3.12+ and the dependencies declared in `pyproject.toml`.

### Windows installer and runner

From a PowerShell prompt in the project directory:

```powershell
.\install-chaosnet.ps1
.\run.py
```

The installer creates `.venv` and installs ChaosNet in editable mode. `run.py`
automatically uses that environment when present, so it is the recommended
launcher for both the UI and command-line options. Npcap is not installed
silently; use the visible prerequisite flow in the Windows setup page.

```powershell
python -m pip install -e .
python -m chaosnet
```

On Windows, that is the only launch command needed. The app detects the active private IPv4 network, performs bounded active discovery across that validated `/24` through `/29` subnet, resolves responding device names, checks Npcap and administrator access, and lets the operator select targets. If Npcap is missing, setup can download the current official signed installer from `npcap.com`, verify its Authenticode publisher, and open the interactive installer. Use `python -m chaosnet --demo` only when you explicitly want synthetic Demo Mode.

From this checkout, when dependencies are already installed:

```powershell
.\launch-chaosnet.ps1
```

Real Linux gateway/bridge activation is deliberately separate from Demo Mode. Start with a read-only validation:

```bash
sudo chaosnet-real validate --config /etc/chaosnet/gateway.json
```

See [the real-backend deployment guide](docs/linux-real-backend.md) before enabling it.

The older two-adapter WinDivert gateway/bridge mode remains available for preconfigured topologies:

```powershell
python -m chaosnet --windows-real-config C:\ProgramData\ChaosNet\windows-gateway.json
```

For the normal single-adapter Windows workflow, use the in-app setup described by the [Windows ARP lab guide](docs/windows-arp-lab.md). ChaosNet reads the active Windows route, actively touches only the validated private subnet to populate Windows' neighbor cache, resolves responding names, and builds an exact gateway/victim IP+MAC allowlist from the operator's selections. Sleeping devices, Wi-Fi client isolation, and IPv6-only traffic may remain outside this IPv4 ARP path.

Keyboard shortcuts:

- `Ctrl+N` — new experiment
- `Ctrl+P` — command deck
- `Ctrl+R` — replay the last experiment
- `Ctrl+E` — export the completed report
- `Esc` — close the command deck

Starting chaos is intentionally not bound to a single shortcut.

## First experiment

1. Select **New experiment** or a Quick Chaos card. **Entire Network** is the default scope.
2. Choose a scope, optional exclusions, profile, and baseline duration.
3. Begin bounded network-wide and per-device baseline collection.
4. Deliberately select **Start Chaos** once the baseline is locked.
5. Observe network health, per-device impact, the network map, and attributed timeline events.
6. Select the always-reachable **Stop & Recover** control.
7. Wait for every affected device to stabilize, review the resilience ranking, then export or replay.

## Architecture

```text
QML UI
  ↓ Qt property/signal bridge
Experiment lifecycle + network/device analysis
  ↓
ChaosBackend interface ── Safe Demo / Linux tc / Windows Npcap ARP relay / WinDivert
  ↓
SQLite repository + local reports
```

Key packages:

- `chaosnet/core` — lifecycle and event contracts
- `chaosnet/backends` — capability boundary and safe demo implementation
- `chaosnet/experiments` — baseline, profiles, interpolation, recovery, scoring
- `chaosnet/models` — validated Pydantic records
- `chaosnet/storage` — SQLAlchemy/SQLite persistence
- `chaosnet/reporting` — privacy-conscious local exports
- `chaosnet/ui` — PySide6 bridge and modular Qt Quick UI

## Data and privacy

ChaosNet uploads no telemetry. On Windows, application data is stored under `%LOCALAPPDATA%\ChaosNet`; set `CHAOSNET_DATA_DIR` to choose another directory. Reports are written beneath the same data directory.

## Emergency recovery

Safe Demo owns no operating-system network rules. The Windows setup screen offers exact-peer corrective recovery when it detects an unfinished generated ARP relay session. Real WinDivert state remains a process-owned handle; real Linux state is ownership-tagged tc/IFB configuration.

```powershell
chaosnet-recover status --config C:\ProgramData\ChaosNet\windows-gateway.json
chaosnet-recover recover --config C:\ProgramData\ChaosNet\windows-gateway.json
```

The commands above remain available for legacy WinDivert deployments. The normal Windows ARP workflow performs recovery from the setup UI and never makes broad firewall or routing changes.

## Tests

```powershell
pytest
ruff check .
```

Tests use in-memory/mock-safe behavior and temporary SQLite databases. They do not cause network disruption.

## Supported capability matrix

| Capability | Safe Demo | Linux gateway/bridge | Windows desktop |
| --- | :---: | :---: | :---: |
| Latency, loss, jitter, bandwidth | Synthetic | Real `tc`/`netem` | Real Npcap relay or WinDivert scheduling/drop |
| Blackout | Synthetic | Real packet loss | Real packet drop |
| DNS failure, MTU | Synthetic | Unavailable | Real packet drop on the configured IPv4 relay path |
| Application scope | Synthetic | Unavailable | Unavailable |
| Entire network / device / group | Synthetic | Configured addresses/subnets | UI-selected exact addresses |
| Local scope | Synthetic | Unavailable | Unavailable |
| Reliable device exclusions | Synthetic | Flower filters | Protected/bypass address policy |
| Gateway / bridge mode | Gateway simulation | Explicit existing topology | Single-adapter ARP lab or existing forwarded topology |
| Cleanup verification | In-memory ownership | Owned filters and IFBs | Corrective ARP or owned process handle closed |

## Roadmap and limitations

The foundation favors bounded, attributable behavior over feature count. The Windows desktop reports real engine counters only in real mode and synthetic values only in Demo mode. Neither real backend constructs a topology. The Windows single-adapter ARP path is currently IPv4-focused. DNS failure and MTU enforcement are implemented for packets that traverse the real relay/forwarding path; IPv6/NDP-only traffic can bypass that ARP path. Duplication/reordering, application targeting, PDF export, and packet payload inspection are not implemented. A two-adapter bridge requires a separately provisioned topology and is not enabled by the single-adapter UI.
