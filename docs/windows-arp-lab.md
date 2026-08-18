# Windows isolated ARP lab mode

This mode is only for an isolated IPv4 Ethernet lab that you own or are explicitly authorized to disrupt. It deliberately redirects exact configured test-client/gateway pairs through ChaosNet on one Windows interface. It must not be used on shared, production, public, campus, workplace, hotel, or third-party networks.

Unlike the normal Windows gateway backend, this path does not require a second adapter. Npcap captures only allowlisted IPv4 frames addressed to the configured redirector MAC. ChaosNet applies the selected impairment in memory and immediately relays each frame to the exact configured gateway or victim MAC. It does not persist packet payloads.

## Hard limits

- One private IPv4 subnet between `/24` and `/29`.
- One exact active interface selected from the Windows default route; no fallback to other adapters.
- One exact gateway IP/MAC and at most eight exact victim IP/MAC pairs.
- The Windows redirector address must be protected and cannot be targeted.
- No IPv6 redirection, broadcast forwarding, hostname targeting, or address-range scanning. Device choices come only from the active adapter's existing Windows neighbor cache.
- Maximum activation is ten minutes; the example uses five.
- Packet and byte queues are bounded. Overflow stops the relay rather than expanding indefinitely.
- Stop, timeout, engine failure, and normal application exit send repeated corrective ARP replies to both peers.

“Entire Network” in this mode means every victim explicitly present in the configuration—not every device found on the subnet.

## Prerequisites

1. Install [Npcap](https://npcap.com/#download) using its standard Windows installer. The app also provides a **Get Npcap** button.
2. Install ChaosNet; Scapy is included automatically on Windows:

   ```powershell
   python -m pip install -e .
   ```

The UI checks Npcap, Scapy, administrator access, the active private `/24` through `/29` network, and the gateway mapping. It never asks the operator to create or edit JSON. The generated exact-peer recovery configuration is stored under `%LOCALAPPDATA%\ChaosNet`.

## Launch

Launch from the project directory:

```powershell
python -m chaosnet
```

Everything after launch is in the app:

1. Review the detected adapter, local IPv4 address, subnet, and protected gateway.
2. Select one to eight observed lab devices.
3. Choose the maximum active duration and confirm authorization.
4. Use **Restart as Admin** if the prerequisite card requests it.
5. Select **Configure Real Windows Lab**, then begin the baseline.

Beginning baseline starts a zero-impairment allowlisted relay. Generate traffic from each configured test client. ChaosNet refuses to become Ready unless it actually relays traffic. **Start Chaos** activates the chosen latency, jitter, packet-loss, bandwidth, blackout, or composite profile.

**Stop & Recover** stops capture, flushes delayed packets, repeatedly advertises the real gateway and victim mappings to both peers, and runs bounded reachability probes.

## Crash recovery

If the process was terminated before cleanup, launch ChaosNet again as administrator. The setup page displays **Recover Previous Session**. It sends corrective replies only for the exact generated pairs and clears ownership metadata after successful recovery.

## Known boundaries

Switch client isolation, dynamic ARP inspection, static ARP entries, host firewalls, VPN adapters, or endpoint security may intentionally prevent redirection. ChaosNet reports activation failure; it does not attempt to bypass those controls. IPv6 traffic is outside this mode and remains unaffected.
