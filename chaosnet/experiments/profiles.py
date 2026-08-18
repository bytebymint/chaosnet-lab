from __future__ import annotations

import hashlib
import random

from chaosnet.models.experiment import ChaosProfile, Impairment, ProfilePoint


def interpolate_profile(profile: ChaosProfile, elapsed_seconds: float) -> Impairment:
    points = sorted(profile.points, key=lambda point: point.at_seconds)
    if elapsed_seconds <= points[0].at_seconds:
        return points[0].impairment.model_copy(deep=True)
    if elapsed_seconds >= points[-1].at_seconds:
        return points[-1].impairment.model_copy(deep=True)
    for left, right in zip(points, points[1:], strict=False):
        if left.at_seconds <= elapsed_seconds <= right.at_seconds:
            span = right.at_seconds - left.at_seconds
            fraction = 0 if span == 0 else (elapsed_seconds - left.at_seconds) / span
            if left.impairment.blackout or right.impairment.blackout:
                return left.impairment.model_copy(deep=True)
            bandwidth = None
            if (
                left.impairment.bandwidth_mbps is not None
                and right.impairment.bandwidth_mbps is not None
            ):
                bandwidth = left.impairment.bandwidth_mbps + fraction * (
                    right.impairment.bandwidth_mbps - left.impairment.bandwidth_mbps
                )
            return Impairment(
                latency_ms=left.impairment.latency_ms
                + fraction * (right.impairment.latency_ms - left.impairment.latency_ms),
                jitter_ms=left.impairment.jitter_ms
                + fraction * (right.impairment.jitter_ms - left.impairment.jitter_ms),
                loss_percent=left.impairment.loss_percent
                + fraction * (right.impairment.loss_percent - left.impairment.loss_percent),
                bandwidth_mbps=bandwidth,
                direction=left.impairment.direction,
                dns_failure=left.impairment.dns_failure,
                mtu_bytes=left.impairment.mtu_bytes,
            )
    return points[-1].impairment.model_copy(deep=True)


def seeded_random_profile(seed: str, duration_seconds: int = 60) -> ChaosProfile:
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    randomizer = random.Random(int.from_bytes(digest[:8], "big"))
    points: list[ProfilePoint] = []
    for second in range(0, duration_seconds + 1, 10):
        points.append(
            ProfilePoint(
                at_seconds=second,
                impairment=Impairment(
                    latency_ms=randomizer.uniform(20, 200),
                    jitter_ms=randomizer.uniform(2, 45),
                    loss_percent=randomizer.uniform(0, 8),
                    bandwidth_mbps=randomizer.uniform(3, 30),
                ),
            )
        )
    return ChaosProfile(
        name="Seeded random chaos",
        description=f"Deterministic bounded conditions generated from {seed}.",
        duration_seconds=duration_seconds,
        points=points,
    )


PRESET_PROFILES: dict[str, ChaosProfile] = {
    "Maximum Chaos": ChaosProfile(
        name="Maximum Chaos",
        description="Extreme network devastation: up to 10,000 ms delay, 90% loss, dialup-level bandwidth, DNS kill, MTU restriction, and blackout.",
        duration_seconds=90,
        points=[
            ProfilePoint(
                at_seconds=0,
                impairment=Impairment(
                    latency_ms=1000,
                    jitter_ms=500,
                    loss_percent=30,
                    bandwidth_mbps=0.5,
                    dns_failure=True,
                    mtu_bytes=576,
                ),
            ),
            ProfilePoint(
                at_seconds=15,
                impairment=Impairment(
                    latency_ms=3000,
                    jitter_ms=1500,
                    loss_percent=60,
                    bandwidth_mbps=0.1,
                    dns_failure=True,
                    mtu_bytes=576,
                ),
            ),
            ProfilePoint(
                at_seconds=30,
                impairment=Impairment(
                    latency_ms=10000,
                    jitter_ms=2500,
                    loss_percent=85,
                    bandwidth_mbps=0.01,
                    dns_failure=True,
                    mtu_bytes=576,
                ),
            ),
            ProfilePoint(
                at_seconds=45,
                impairment=Impairment(blackout=True),
            ),
            ProfilePoint(
                at_seconds=65,
                impairment=Impairment(
                    latency_ms=10000,
                    jitter_ms=2000,
                    loss_percent=70,
                    bandwidth_mbps=0.02,
                    dns_failure=True,
                    mtu_bytes=576,
                ),
            ),
            ProfilePoint(
                at_seconds=80,
                impairment=Impairment(
                    latency_ms=4000,
                    jitter_ms=1000,
                    loss_percent=40,
                    bandwidth_mbps=0.2,
                    dns_failure=True,
                    mtu_bytes=576,
                ),
            ),
            ProfilePoint(
                at_seconds=90,
                impairment=Impairment(
                    latency_ms=1000,
                    jitter_ms=300,
                    loss_percent=20,
                    bandwidth_mbps=1.0,
                    dns_failure=True,
                ),
            ),
        ],
    ),
    "+10,000 ms Latency (MAX)": ChaosProfile(
        name="+10,000 ms Latency (MAX)",
        description="Absolute maximum 10-second fixed delay applied to all forwarded packets.",
        duration_seconds=60,
        points=[
            ProfilePoint(
                at_seconds=0,
                impairment=Impairment(latency_ms=10000, jitter_ms=500),
            )
        ],
    ),
    "Unstable Home Network": ChaosProfile(
        name="Unstable Home Network",
        description="A network-wide sequence of delay, loss, constrained bandwidth, and outage.",
        duration_seconds=70,
        points=[
            ProfilePoint(at_seconds=0, impairment=Impairment(latency_ms=20)),
            ProfilePoint(
                at_seconds=15,
                impairment=Impairment(latency_ms=80, jitter_ms=18, loss_percent=2),
            ),
            ProfilePoint(
                at_seconds=30,
                impairment=Impairment(
                    latency_ms=180, jitter_ms=42, loss_percent=8, bandwidth_mbps=8
                ),
            ),
            ProfilePoint(at_seconds=45, impairment=Impairment(blackout=True)),
            ProfilePoint(
                at_seconds=50,
                impairment=Impairment(
                    latency_ms=90, jitter_ms=20, loss_percent=3, bandwidth_mbps=15
                ),
            ),
            ProfilePoint(at_seconds=70, impairment=Impairment(latency_ms=20)),
        ],
    ),
    "Bad Wi-Fi": ChaosProfile(
        name="Bad Wi-Fi",
        description="Variable latency, mild loss, and constrained throughput.",
        duration_seconds=60,
        points=[
            ProfilePoint(at_seconds=0, impairment=Impairment(latency_ms=20, bandwidth_mbps=50)),
            ProfilePoint(
                at_seconds=15,
                impairment=Impairment(
                    latency_ms=80, jitter_ms=18, loss_percent=2, bandwidth_mbps=20
                ),
            ),
            ProfilePoint(
                at_seconds=30,
                impairment=Impairment(
                    latency_ms=180, jitter_ms=42, loss_percent=8, bandwidth_mbps=6
                ),
            ),
            ProfilePoint(
                at_seconds=45,
                impairment=Impairment(
                    latency_ms=60, jitter_ms=12, loss_percent=1, bandwidth_mbps=15
                ),
            ),
            ProfilePoint(at_seconds=60, impairment=Impairment(latency_ms=20, bandwidth_mbps=50)),
        ],
    ),
    "Packet Loss 5%": ChaosProfile(
        name="Packet Loss 5%",
        description="A steady, controlled five-percent simulated loss condition.",
        duration_seconds=60,
        points=[ProfilePoint(at_seconds=0, impairment=Impairment(loss_percent=5))],
    ),
    "DNS Failure": ChaosProfile(
        name="DNS Failure",
        description="Drop traditional DNS and DNS-over-TLS packets for a bounded failure window.",
        duration_seconds=60,
        points=[ProfilePoint(at_seconds=0, impairment=Impairment(dns_failure=True))],
    ),
    "MTU Blackhole 1200": ChaosProfile(
        name="MTU Blackhole 1200",
        description="Drop packets larger than 1200 bytes to expose path-MTU sensitivity.",
        duration_seconds=60,
        points=[ProfilePoint(at_seconds=0, impairment=Impairment(mtu_bytes=1200))],
    ),
    "+100 ms Latency": ChaosProfile(
        name="+100 ms Latency",
        description="A steady 100 ms simulated delay with light variation.",
        duration_seconds=60,
        points=[ProfilePoint(at_seconds=0, impairment=Impairment(latency_ms=100, jitter_ms=8))],
    ),
    "Intermittent": ChaosProfile(
        name="Intermittent",
        description="Scripted short connectivity interruptions.",
        duration_seconds=60,
        points=[
            ProfilePoint(at_seconds=0, impairment=Impairment(latency_ms=25)),
            ProfilePoint(at_seconds=15, impairment=Impairment(blackout=True)),
            ProfilePoint(at_seconds=19, impairment=Impairment(latency_ms=45, loss_percent=2)),
            ProfilePoint(at_seconds=38, impairment=Impairment(blackout=True)),
            ProfilePoint(at_seconds=41, impairment=Impairment(latency_ms=25)),
        ],
    ),
}
