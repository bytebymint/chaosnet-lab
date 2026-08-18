# Windows real gateway/bridge backend

ChaosNet's Windows desktop can impair real packets already forwarded through the machine. It uses the official WinDivert 2.2 `NETWORK_FORWARD` layer. It does not create a gateway, bridge, NAT, route, DHCP service, or interception path.

Use this only on a network you own or are explicitly authorized to disrupt. Start with isolated test clients and a protected management address.

## Prepare the forwarded path

The Windows computer needs two distinct, connected adapters. Configure either a routed/NAT gateway with IP forwarding enabled for each authorized address family on both named interfaces, or an existing controlled bridge whose traffic is visible at WinDivert's forwarding layer.

ChaosNet validates adapter state, then opens a zero-impairment baseline. It refuses to become Ready unless real forwarded packets are captured and reinjected. This runtime proof is required because adapter state alone cannot prove that a bridge exposes packets at `NETWORK_FORWARD`.

## Install WinDivert

Download the official signed WinDivert 2.2.2 package from [WinDivert releases](https://github.com/basil00/WinDivert/releases). Keep the architecture-matched `WinDivert.dll` and its signed driver file from the distribution together in a protected application directory. Do not use an unsigned driver.

ChaosNet loads the DLL from the exact absolute path in the configuration. WinDivert handle creation requires an elevated process.

## Configure the authorized boundary

Copy either [windows-gateway.example.json](../config/windows-gateway.example.json) or [windows-bridge.example.json](../config/windows-bridge.example.json) outside the repository. Replace all example values, then set:

```json
"enabled": true,
"authorization_acknowledgement": "I_AM_AUTHORIZED_TO_IMPAIR_THIS_NETWORK"
```

- `downstream_subnets` and the two resolved interface indexes form the hard packet-filter boundary. `/0`, loopback, and multicast ranges are rejected.
- `protected_addresses` always bypass impairment. Put the management/control-plane address here.
- `device_addresses` enables device and group targeting. Out-of-boundary addresses are rejected.
- `device_groups` may contain only configured device IDs.
- Queue packet/byte settings provide hard memory bounds. Overflow is counted and dropped.

## Launch the real desktop

Open PowerShell as Administrator:

```powershell
python -m chaosnet --windows-real-config C:\ProgramData\ChaosNet\windows-gateway.json
```

Generate traffic from a downstream test client during baseline. The desktop remains `FAILED TO PREPARE` if it observes no forwarded packet. Once Ready, deliberately press **Start Chaos**.

The Windows desktop supports the same currently implemented real impairment set as the Linux backend:

- latency, jitter, random packet loss, blackout, and aggregate directional bandwidth scheduling;
- entire-network, configured-device, and configured-group scopes;
- configured exclusions and protected-address bypass;
- time-varying composite profiles;
- live engine-derived byte, packet, loss, delay, and queue telemetry;
- gateway and runtime-proven bridge operation;
- bounded recovery probes, reports, history, and cleanup verification.

DNS failure, MTU mutation, packet duplication/reordering, application scope, and local-host scope are not implemented by either real backend and remain unavailable.

## Stop, crash, and recovery

**Stop & Recover** closes only ChaosNet's owned WinDivert handle, flushes its delayed queue, and probes configured affected addresses. It never deletes routes, firewall rules, bridges, or adapters.

If the application exits or crashes, Windows closes the process-owned WinDivert handle and normal forwarding resumes. Inspect or clear stale ownership metadata from an elevated console:

```powershell
chaosnet-recover status --config C:\ProgramData\ChaosNet\windows-gateway.json
chaosnet-recover recover --config C:\ProgramData\ChaosNet\windows-gateway.json
```

Recovery refuses to clear Windows ownership while the recorded process remains alive. Use **Stop & Recover** or close that exact process first.

## Operational limits

- Forwarding/NAT/bridge construction stays under the operator's control.
- Captured payloads are not logged or persisted.
- Packet bytes are not modified, so checksums do not require recalculation.
- Unmapped addresses are affected by Entire Network scope when inside an authorized subnet; per-device attribution requires an explicit mapping.
- Keep a protected management path and physical access available during first deployment.
