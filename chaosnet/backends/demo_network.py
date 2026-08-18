from __future__ import annotations

from chaosnet.experiments.network import calculate_device_health
from chaosnet.models.network import DeviceGroup, DeviceMetric, NetworkDevice

DEMO_DEVICE_SPECS = [
    ("work-laptop", "Work Laptop", 2.4, 3.2, 27),
    ("phone", "Phone", 3.1, 0.8, 18),
    ("tablet", "Tablet", 4.0, 0.5, 11),
    ("smart-tv", "Smart TV", 5.8, 6.4, 9),
    ("ps5", "PS5", 3.3, 8.1, 31),
    ("camera", "Camera", 7.1, 1.1, 4),
    ("printer", "Network Printer", 4.7, 0.1, 2),
    ("gaming-pc", "Gaming PC", 2.1, 5.6, 35),
    ("smart-hub", "Smart Hub", 6.2, 0.2, 7),
    ("xbox", "Xbox", 3.6, 4.8, 22),
    ("desktop", "Desktop", 2.7, 2.4, 19),
    ("e-reader", "E-reader", 8.0, 0.1, 3),
    ("media-box", "Media Box", 5.2, 3.7, 12),
    ("unknown-14", None, 9.1, 0.3, 5),
]


def build_demo_devices() -> list[NetworkDevice]:
    devices: list[NetworkDevice] = []
    for index, (device_id, name, latency, traffic, connections) in enumerate(
        DEMO_DEVICE_SPECS, start=10
    ):
        metric = DeviceMetric(
            latency_ms=latency,
            loss_percent=0,
            traffic_mbps=traffic,
            connections=connections,
            failures=0,
            reachable=True,
            dns_success=True,
            probe_success=True,
        )
        devices.append(
            NetworkDevice(
                id=device_id,
                ip=f"192.0.2.{index}",
                detected_name=name,
                vendor=None,
                metric=metric,
                health_score=calculate_device_health(metric, metric),
            )
        )
    return devices


def build_demo_groups() -> list[DeviceGroup]:
    return [
        DeviceGroup(id="gaming", name="Gaming", device_ids=["gaming-pc", "ps5", "xbox"]),
        DeviceGroup(
            id="iot",
            name="IoT",
            device_ids=["smart-tv", "camera", "smart-hub", "media-box"],
        ),
        DeviceGroup(id="work", name="Work", device_ids=["work-laptop", "desktop"]),
    ]


DEMO_RECOVERY_SECONDS = {
    "gaming-pc": 1.8,
    "work-laptop": 2.1,
    "phone": 2.7,
    "tablet": 3.2,
    "desktop": 3.6,
    "printer": 4.0,
    "e-reader": 4.3,
    "camera": 5.2,
    "smart-hub": 5.8,
    "media-box": 6.2,
    "smart-tv": 6.9,
    "xbox": 7.4,
    "unknown-14": 7.8,
    "ps5": 8.4,
}


DEMO_SENSITIVITY = {
    "phone": (0.72, 0.70),
    "gaming-pc": (0.85, 0.82),
    "work-laptop": (0.90, 0.86),
    "ps5": (1.20, 1.30),
    "smart-tv": (1.10, 1.16),
    "camera": (1.05, 1.08),
}
