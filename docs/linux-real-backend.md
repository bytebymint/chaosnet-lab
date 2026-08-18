# Linux gateway/bridge backend

ChaosNet can apply real Linux `tc`/`netem` impairments to an already configured,
explicitly authorized gateway or bridge path. Safe Demo remains the default. The real
backend does not create routes or bridges, enable forwarding, change firewall rules,
or place itself into a traffic path.

## Safety boundary

The backend fails closed unless all of these are true:

- it is running as root on Linux with `iproute2` and IFB support;
- the JSON configuration has `enabled: true` and the exact authorization acknowledgement;
- distinct upstream and downstream interfaces exist and are up;
- every protected/device address belongs to an authorized downstream subnet;
- at least one control-plane address is protected, unless the operator explicitly overrides it;
- gateway mode already has forwarding, an upstream default route, and downstream routes;
- bridge mode already has both ports enslaved to the configured bridge;
- no other ChaosNet-owned experiment is recorded as active.

The implementation adds ingress filters with unique preferences and redirects only matched
traffic into uniquely named IFB devices. `netem` lives on those owned IFBs, so ChaosNet does
not replace the physical interface's root queue discipline. Cleanup removes the exact owned
filter preferences and IFBs. An existing `clsact` is reused; a ChaosNet-created `clsact` is
removed only when no filters remain.

## Configure

Copy either `config/linux-gateway.example.json` or `config/linux-bridge.example.json` outside
the source checkout. Replace every interface, subnet, protected address, and device mapping
with values for the authorized lab. The example uses documentation addresses and is disabled.

After review, set:

```json
"enabled": true,
"authorization_acknowledgement": "I_AM_AUTHORIZED_TO_IMPAIR_THIS_NETWORK"
```

`protected_addresses` should include the management client used to control or recover the
gateway. Device and group targeting resolves only IDs listed in `device_addresses`.

## Validate without applying impairment

```bash
sudo chaosnet-real validate --config /etc/chaosnet/gateway.json
```

This performs read-only platform, interface, forwarding/routing, or bridge-membership checks.

## Run

Entire authorized network, excluding a configured device:

```bash
sudo chaosnet-real run \
  --config /etc/chaosnet/gateway.json \
  --profile "Unstable Home Network" \
  --scope entire_network \
  --exclude printer \
  --yes
```

One device or a group of configured IDs:

```bash
sudo chaosnet-real run --config /etc/chaosnet/gateway.json \
  --profile "Bad Wi-Fi" --scope device --target work-laptop --yes

sudo chaosnet-real run --config /etc/chaosnet/gateway.json \
  --profile "Bad Wi-Fi" --scope device_group \
  --target console-a --target console-b --yes
```

The process applies both path directions, advances the selected profile, and removes and
verifies owned objects when the profile finishes. Pressing Ctrl+C requests the same cleanup.

## Crash recovery

```bash
sudo chaosnet-recover status --config /etc/chaosnet/gateway.json
sudo chaosnet-recover recover --config /etc/chaosnet/gateway.json
```

Recovery uses the serialized experiment ID, interfaces, IFB names, filter protocols, and
filter preferences. It does not perform broad `tc`, route, bridge, firewall, or interface
resets.

The real runner and recovery command use the absolute `state_database_path` from the JSON
configuration (default `/var/lib/chaosnet/chaosnet.db`), so elevated runs do not silently
split ownership state across different users' home directories.

## Current limits

- Real activation is intentionally an explicit operator command; the desktop UI remains the
  synthetic visualization and reporting laboratory.
- Device identities are configuration mappings, not inferred vendors or hostnames.
- The backend implements latency, jitter, random loss, bandwidth rate, blackout, composite
  profiles, device/group targeting, and exclusions. It does not claim DNS failure, MTU,
  duplication, reordering, or application/traffic-class targeting.
- `netem` timing and rate accuracy are bounded by kernel timers and may produce bursts.
- Only traffic entering the configured controlled interfaces and matching authorized subnets
  is redirected. Traffic outside that path is untouched.

Upstream references: [tc-netem(8)](https://man7.org/linux/man-pages/man8/tc-netem.8.html),
[tc-flower(8)](https://man7.org/linux/man-pages/man8/tc-flower.8.html), and
[tc-mirred(8)](https://man7.org/linux/man-pages/man8/tc-mirred.8.html).
