from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
import base64
import io
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from .evaluate import Evaluation
from .io import write_json
from .models import RoutePoint
from .scenario import Scenario, scenario_metadata
from .signalgen import Observation


def _fig_to_base64(fig: plt.Figure) -> str:
    buf = io.BytesIO()
    fig.tight_layout()
    fig.savefig(buf, format="png", dpi=140)
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _route_plot(scenario: Scenario, evaluations: list[Evaluation]) -> str:
    lats = [f.latitude for f in scenario.frames]
    lons = [f.longitude for f in scenario.frames]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(lons, lats, color="black", linewidth=1.5, label="Route")
    ax.scatter([scenario.beacon_longitude], [scenario.beacon_latitude], c="red", marker="x", s=80, label="Beacon")
    for ev in evaluations:
        frame_map = {row["frame_index"]: row for row in ev.per_frame}
        tp_lons = [scenario.frames[i].longitude for i, row in frame_map.items() if row["outcome"] == "tp"]
        tp_lats = [scenario.frames[i].latitude for i, row in frame_map.items() if row["outcome"] == "tp"]
        fn_lons = [scenario.frames[i].longitude for i, row in frame_map.items() if row["outcome"] == "fn"]
        fn_lats = [scenario.frames[i].latitude for i, row in frame_map.items() if row["outcome"] == "fn"]
        if tp_lons:
            ax.scatter(tp_lons, tp_lats, s=12, alpha=0.65, label=f"{ev.name} TP")
        if fn_lons:
            ax.scatter(fn_lons, fn_lats, s=20, marker="s", alpha=0.8, label=f"{ev.name} Miss")
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.set_title("Route context with beacon and detection outcomes")
    ax.grid(True, alpha=0.2)
    ax.legend(loc="best", fontsize=8)
    return _fig_to_base64(fig)


def _timeline_plot(observations: list[Observation], evaluations: list[Evaluation]) -> str:
    t = np.array([o.timestamp_s for o in observations], dtype=np.float64)
    fig, ax = plt.subplots(figsize=(10, 4.8))
    ax.plot(t, [1.0 if o.beacon_active else 0.0 for o in observations], label="Beacon active", linewidth=1.5)
    ax.plot(t, [1.0 if o.interferer_active else 0.0 for o in observations], label="Interferer active", linewidth=1.2)
    ax.plot(t, [1.0 if o.receiver_available else 0.0 for o in observations], label="Receiver available", linewidth=1.2)
    for ev in evaluations:
        det = [1.0 if r["detected"] and r["receiver_available"] else 0.0 for r in ev.per_frame]
        ax.plot(t, det, linestyle="--", linewidth=1.0, label=f"{ev.name} detect")
    ax.set_ylim(-0.1, 1.2)
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("State")
    ax.set_title("Encounter timeline")
    ax.grid(True, alpha=0.2)
    ax.legend(loc="best", fontsize=8)
    return _fig_to_base64(fig)


def _spectrum_plot(observations: list[Observation], idx: int, sample_rate_hz: float) -> str:
    obs = observations[idx]
    spec = np.fft.fftshift(np.fft.fft(obs.iq))
    freq = np.fft.fftshift(np.fft.fftfreq(obs.iq.size, d=1.0 / sample_rate_hz))
    mag = 20 * np.log10(np.maximum(np.abs(spec), 1e-12))
    fig, ax = plt.subplots(figsize=(9, 3.5))
    ax.plot(freq, mag, linewidth=1.0)
    ax.set_xlabel("Baseband frequency (Hz)")
    ax.set_ylabel("Magnitude (dB rel)")
    ax.set_title(f"Representative spectrum at frame {idx} (t={obs.timestamp_s:.1f}s)")
    ax.grid(True, alpha=0.2)
    return _fig_to_base64(fig)


def _metrics_table(evaluations: list[Evaluation]) -> str:
    rows = []
    keys = [
        "detection_rate",
        "miss_rate",
        "false_alarm_rate",
        "first_detection_latency_s",
        "available_frames",
        "unavailable_frames",
    ]
    for ev in evaluations:
        cells = [f"<td>{ev.name}</td>"]
        for key in keys:
            val = ev.metrics.get(key)
            if val is None:
                cells.append("<td>undefined</td>")
            elif key.endswith("_frames"):
                cells.append(f"<td>{int(val)}</td>")
            else:
                cells.append(f"<td>{val:.4f}</td>")
        rows.append("<tr>" + "".join(cells) + "</tr>")
    header = "".join(f"<th>{h}</th>" for h in ["Detector"] + keys)
    return f"<table><thead><tr>{header}</tr></thead><tbody>{''.join(rows)}</tbody></table>"


def _rf_plot(points: list[RoutePoint], summary: dict[str, object]) -> str:
    t = [p.timestamp_s if p.timestamp_s is not None else float(p.index) for p in points]
    fig, axes = plt.subplots(3, 1, figsize=(9, 7), sharex=True)

    acc = [(ti, p.gps_accuracy_m) for ti, p in zip(t, points) if p.gps_accuracy_m is not None]
    if acc:
        axes[0].plot([a for a, _ in acc], [b for _, b in acc], color="#1677ff")
    axes[0].set_ylabel("GPS accuracy (m)")
    axes[0].grid(alpha=0.3)

    lat = [(ti, p.link_latency_ms) for ti, p in zip(t, points) if p.link_latency_ms is not None]
    if lat:
        axes[1].plot([a for a, _ in lat], [b for _, b in lat], color="#13a8a8")
    link = summary.get("link")
    if isinstance(link, dict):
        for zone in link.get("deadZones", []):
            a = next((ti for ti, p in zip(t, points) if p.index == zone["startIndex"]), None)
            b = next((ti for ti, p in zip(t, points) if p.index == zone["endIndex"]), None)
            if a is not None and b is not None:
                axes[1].axvspan(a, b, color="#ff4d4f", alpha=0.25)
    axes[1].set_ylabel("Link latency (ms)")
    axes[1].grid(alpha=0.3)

    rssi = [(ti, p.beacon_rssi_dbm) for ti, p in zip(t, points) if p.beacon_rssi_dbm is not None]
    if rssi:
        axes[2].plot([a for a, _ in rssi], [b for _, b in rssi], color="#fa8c16", label="Beacon RSSI")
        axes[2].axhline(float(summary.get("receiverSensitivityDbm", -100.0)), color="#cf1322", linestyle="--", label="Sensitivity")
        axes[2].legend(loc="lower right")
    axes[2].set_ylabel("Beacon RSSI (dBm)")
    axes[2].set_xlabel("Time (s)")
    axes[2].grid(alpha=0.3)
    return _fig_to_base64(fig)


def _rf_section(points: list[RoutePoint], summary: dict[str, object] | None) -> str:
    if not summary:
        return (
            "<h2>Observed RF telemetry</h2>"
            "<p>No device RF telemetry was attached to this run (older client or non-instrumented export).</p>"
        )
    health = summary.get("health") or {}
    gps = summary.get("gps") or {}
    link = summary.get("link") or {}
    beacon = summary.get("beacon") or {}
    parts = [
        "<h2>Observed RF telemetry</h2>",
        f"<p>Data source: <strong>{(summary.get('provenance') or {}).get('label', 'unknown')}</strong> "
        f"{(summary.get('provenance') or {}).get('sampleCounts', {})}"
        + (
            " &mdash; <em>simulated values are synthetic, not field measurements.</em>"
            if (summary.get("provenance") or {}).get("label") in {"simulated", "mixed"}
            else ""
        )
        + "</p>",
        f"<p>RF health: <code>{health.get('score', 'n/a')}</code> ({health.get('label', 'n/a')}) &nbsp; "
        f"Samples: <code>{summary.get('sampleCount')}</code></p>",
        "<ul>",
    ]
    if gps:
        parts.append(
            f"<li>GPS accuracy mean/p95/worst: {gps.get('meanAccuracyM')} / {gps.get('p95AccuracyM')} / "
            f"{gps.get('worstAccuracyM')} m; mocked-location samples: {gps.get('mockedSamples')}</li>"
        )
    if link:
        parts.append(
            f"<li>Link availability {float(link.get('availability') or 0) * 100:.1f}%, latency mean/p95 "
            f"{link.get('latencyMeanMs')} / {link.get('latencyP95Ms')} ms, handoffs {link.get('handoffs')}, "
            f"technology mix {link.get('technologyMix')}, dead zones {len(link.get('deadZones', []))}</li>"
        )
    if beacon:
        fit = beacon.get("pathLossFit")
        fit_txt = (
            f"; fitted path-loss exponent {fit['pathLossExponent']} (R² {fit['rSquared']}, {fit['source']})" if fit else ""
        )
        parts.append(
            f"<li>Beacon RSSI source <strong>{beacon.get('source')}</strong>: min/mean/max "
            f"{beacon.get('minRssiDbm')} / {beacon.get('meanRssiDbm')} / {beacon.get('maxRssiDbm')} dBm; "
            f"min margin over sensitivity {beacon.get('minMarginDb')} dB{fit_txt}</li>"
        )
    parts.append("</ul>")
    parts.append(f'<img src="data:image/png;base64,{_rf_plot(points, summary)}" alt="Observed RF telemetry"/>')
    if beacon and beacon.get("perBeacon"):
        rows = "".join(
            f"<tr><td>{b['id']}</td><td>{b['kind']}</td><td>{b['closestApproachM']}</td><td>{b['peakRssiDbm']}</td>"
            f"<td>{b['peakMarginDb']}</td><td>{'yes' if b['placementOk'] else 'NO - move/boost'}</td></tr>"
            for b in beacon["perBeacon"]
        )
        parts.append(
            "<h3>Beacon placement viability</h3><table><thead><tr><th>Beacon</th><th>Kind</th>"
            "<th>Closest (m)</th><th>Peak RSSI (dBm)</th><th>Margin (dB)</th><th>Placement OK</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>"
        )
    cps = summary.get("checkpoints") or []
    if cps:
        cp_rows = "".join(
            f"<tr><td>{c['label']}</td><td>{c['samples']}</td><td>{'+'.join(c['sources']) or 'n/a'}</td>"
            f"<td>{c['minCellularRssiDbm']}</td><td>{c['meanLatencyMs']}</td><td>{c['bestBeaconRssiDbm']}</td>"
            f"<td>{c['disconnectedSamples']}</td></tr>"
            for c in cps
        )
        parts.append(
            "<h3>RF by checkpoint leg</h3><table><thead><tr><th>Checkpoint</th><th>Samples</th><th>Source</th>"
            "<th>Worst RSSI (dBm)</th><th>Mean latency (ms)</th><th>Best beacon (dBm)</th><th>Disconnected</th></tr></thead>"
            f"<tbody>{cp_rows}</tbody></table>"
        )
    return "".join(parts)


def write_report(
    output_dir: str | Path,
    scenario: Scenario,
    observations: list[Observation],
    evaluations: list[Evaluation],
    detector_configs: dict[str, dict],
    certification: dict[str, object],
    waypoint_summary: dict[str, object],
    rf_summary: dict[str, object] | None = None,
) -> tuple[Path, Path]:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    rf_html = _rf_section(scenario.route_export.points, rf_summary)
    route_img = _route_plot(scenario, evaluations)
    timeline_img = _timeline_plot(observations, evaluations)
    spectrum_a = _spectrum_plot(observations, idx=max(0, len(observations) // 4), sample_rate_hz=scenario.config.sample_rate_hz)
    spectrum_b = _spectrum_plot(observations, idx=max(0, (len(observations) * 3) // 4), sample_rate_hz=scenario.config.sample_rate_hz)

    results = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "route_export": scenario.route_export.to_dict(),
        "scenario": scenario_metadata(scenario),
        "detector_configs": detector_configs,
        "metrics": {ev.name: ev.metrics for ev in evaluations},
        "certification": certification,
        "waypoint_summary": waypoint_summary,
        "rf_summary": rf_summary,
        "assumptions": scenario.assumptions,
    }
    json_path = write_json(results, out / "results.json")

    metrics_table = _metrics_table(evaluations)
    assumptions = "".join(f"<li>{a}</li>" for a in scenario.assumptions)
    limitations = [
        "This is a simulation; it does not identify emitters or classify source ownership/intent.",
        "Modeled amplitudes are relative and not calibrated field-strength measurements.",
        "Route geometry alone cannot recover real obstruction, multipath, or antenna effects.",
        "Beacon RSSI marked 'modeled' is a log-distance estimate from geometry, not a receiver measurement.",
    ]
    limitation_html = "".join(f"<li>{x}</li>" for x in limitations)

    html = f"""<!doctype html>
<html><head><meta charset="utf-8"/>
<title>TrailSignal Report</title>
<style>
body{{font-family:Segoe UI,Arial,sans-serif;margin:24px;line-height:1.45;max-width:1100px}}
img{{max-width:100%;border:1px solid #ddd;border-radius:8px}}
table{{border-collapse:collapse;width:100%}}
th,td{{border:1px solid #ccc;padding:6px 8px;text-align:left}}
th{{background:#f7f7f7}}
code{{background:#f3f3f3;padding:1px 4px;border-radius:4px}}
.note{{background:#fff7e6;border-left:4px solid #faad14;padding:10px 12px}}
</style></head><body>
<h1>TrailSignal RF Test Bench Report</h1>
<p class="note"><strong>Simulation notice:</strong> This report is generated from synthetic baseband I/Q observations replayed along a recorded route.</p>
<h2>Route and encounter context</h2>
<p>Run ID: <code>{scenario.route_export.run.get("id")}</code> &nbsp; Trail: <code>{scenario.route_export.trail.get("name")}</code></p>
<img src="data:image/png;base64,{route_img}" alt="Route plot"/>
<h2>Timeline and detections</h2>
<img src="data:image/png;base64,{timeline_img}" alt="Timeline plot"/>
<h2>Detector comparison</h2>
{metrics_table}
<h2>Route certification outcome</h2>
<p>
  Status: <code>{certification.get("status")}</code> &nbsp;
  Badge: <code>{certification.get("badge")}</code> &nbsp;
  Detector: <code>{certification.get("detector")}</code>
</p>
<p>Criteria: <code>{certification.get("criteriaVersion")}</code></p>
<p>{certification.get("notes")}</p>
<p>
  Waypoint coverage: <code>{waypoint_summary.get("reachedWaypoints")}</code> /
  <code>{waypoint_summary.get("totalWaypoints")}</code>
  ({'n/a' if waypoint_summary.get("coverageRate") is None else f"{float(waypoint_summary.get('coverageRate')) * 100:.1f}%"})
</p>
{rf_html}
<h2>Spectral evidence snapshots</h2>
<img src="data:image/png;base64,{spectrum_a}" alt="Spectrum A"/>
<br/><br/>
<img src="data:image/png;base64,{spectrum_b}" alt="Spectrum B"/>
<h2>Assumptions and provenance</h2>
<ul>{assumptions}</ul>
<p>Machine-readable outputs: <code>{json_path.name}</code></p>
<h2>Limitations</h2>
<ul>{limitation_html}</ul>
</body></html>"""

    html_path = out / "report.html"
    html_path.write_text(html, encoding="utf-8")
    return html_path, json_path
