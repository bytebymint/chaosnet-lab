from __future__ import annotations

import html
import json
from pathlib import Path

from chaosnet.models.experiment import ExperimentRecord


def report_markdown(record: ExperimentRecord) -> str:
    baseline = record.baseline
    peak = record.peak
    recovered = record.recovered
    cleanup = "Verified" if record.cleanup_verified else "WARNING — not verified"
    state_comparison = (
        "Matched the pre-experiment snapshot"
        if record.network_state_before is not None
        and record.network_state_after == record.network_state_before
        else "Unavailable or changed"
    )
    label = "DEMO DATA — synthetic telemetry" if record.demo_data else "Measured telemetry"
    scope_label = record.scope.value.replace("_", " ").upper()
    ranked = sorted(
        record.device_results,
        key=lambda item: item.recovery_score if item.recovery_score is not None else -1,
        reverse=True,
    )
    fastest = min(
        record.device_results,
        key=lambda item: item.recovery_seconds if item.recovery_seconds is not None else 1e9,
        default=None,
    )
    slowest = max(
        record.device_results,
        key=lambda item: item.recovery_seconds or 0,
        default=None,
    )
    device_ranking = (
        "\n".join(
            f"{index}. {item.device_name} — {item.recovery_score or 0} / 100 "
            f"({item.recovery_seconds or 0:.1f} s)"
            for index, item in enumerate(ranked, start=1)
        )
        or "No downstream device results were collected for this scope."
    )
    appendix = "\n\n".join(_device_appendix(item) for item in record.device_results)
    return f"""# ChaosNet Experiment Report

> {label}

**Experiment:** {record.id}  
**Profile:** {record.profile_name}  
**Scope:** {scope_label}  
**Target:** {record.target}  
**Network:** {record.network_id or "Not applicable"}  
**Interface:** {record.interface or "Unknown"}  
**Backend:** {record.backend}  
**Seed:** {record.seed}

## Scope summary

- Detected devices: {record.detected_devices}
- Affected devices: {record.affected_devices}
- Excluded devices: {len(record.excluded_target_ids)}
- Exclusions: {", ".join(record.excluded_target_ids) or "None"}

## Before / During / After

| Metric | Baseline | Peak chaos | Recovered |
| --- | ---: | ---: | ---: |
| Latency | {_metric(baseline, "latency_ms", "ms")} | {_metric(peak, "latency_ms", "ms")} | {_metric(recovered, "latency_ms", "ms")} |
| Jitter | {_metric(baseline, "jitter_ms", "ms")} | {_metric(peak, "jitter_ms", "ms")} | {_metric(recovered, "jitter_ms", "ms")} |
| Packet loss | {_metric(baseline, "loss_percent", "%")} | {_metric(peak, "loss_percent", "%")} | {_metric(recovered, "loss_percent", "%")} |
| DNS | {_metric(baseline, "dns_ms", "ms")} | {_metric(peak, "dns_ms", "ms")} | {_metric(recovered, "dns_ms", "ms")} |
| HTTP | {_metric(baseline, "http_ms", "ms")} | {_metric(peak, "http_ms", "ms")} | {_metric(recovered, "http_ms", "ms")} |

## Recovery

- Full stabilization: {record.recovery_seconds or 0:.2f} seconds
- Network recovery score: {record.recovery_score or 0} / 100
- Fastest device: {_recovery_summary(fastest)}
- Slowest device: {_recovery_summary(slowest)}

## Device resilience ranking

{device_ranking}

## Cleanup verification

- Chaos rules removed: {cleanup}
- Original backend state restored: {cleanup}
- Network state comparison: {state_comparison}
- Network reachability: demo backend only; host network was not modified

## Conclusion

Configured conditions and observed impact are reported separately. In Demo Mode, all observed metrics are synthetic and are never presented as host measurements.

## Device appendix

{appendix or "Not applicable for this experiment."}
"""


def _recovery_summary(result) -> str:
    if result is None:
        return "Unavailable"
    return f"{result.device_name} — {result.recovery_seconds or 0:.1f} seconds"


def _device_appendix(result) -> str:
    return f"""### {result.device_name}

- IP: {result.ip}
- Baseline latency: {_device_metric(result.baseline.latency_ms, "ms")}
- Peak latency: {_device_metric(result.peak.latency_ms if result.peak else None, "ms")}
- Peak loss: {_device_metric(result.peak.loss_percent if result.peak else None, "%")}
- Connection interruptions: {result.connection_interruptions}
- Recovery: {result.recovery_seconds or 0:.1f} seconds
- Recovery score: {result.recovery_score or 0} / 100"""


def _device_metric(value: float | None, suffix: str) -> str:
    return "Unavailable" if value is None else f"{value:.1f} {suffix}"


def _metric(snapshot, name: str, suffix: str) -> str:
    if snapshot is None:
        return "Unavailable"
    value = getattr(snapshot, name)
    return "Unavailable" if value is None else f"{value:.1f} {suffix}"


def report_html(record: ExperimentRecord) -> str:
    markdown = report_markdown(record)
    body = html.escape(markdown)
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><title>{record.id} — ChaosNet report</title>
<style>body{{font:15px/1.6 Inter,Segoe UI,sans-serif;background:#07111c;color:#dce8f3;max-width:920px;margin:48px auto;padding:0 24px}}pre{{white-space:pre-wrap;background:#0d1b29;border:1px solid #294153;border-radius:16px;padding:28px}} </style>
<body><pre>{body}</pre></body></html>"""


def export_reports(record: ExperimentRecord, directory: Path) -> dict[str, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    slug = record.id.lower()
    outputs = {
        "markdown": directory / f"{slug}.md",
        "html": directory / f"{slug}.html",
        "json": directory / f"{slug}.json",
    }
    outputs["markdown"].write_text(report_markdown(record), encoding="utf-8")
    outputs["html"].write_text(report_html(record), encoding="utf-8")
    outputs["json"].write_text(
        json.dumps(record.model_dump(mode="json"), indent=2), encoding="utf-8"
    )
    return outputs
