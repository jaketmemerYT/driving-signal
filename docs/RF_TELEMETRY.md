# Observed RF telemetry

TrailSignal has two complementary views of a drive:

| View | Source | Purpose |
| --- | --- | --- |
| **Simulated** baseband bench | `scenario` / `signalgen` / detectors | Controlled detector evaluation along the recorded geometry |
| **Observed** RF telemetry | The driving app, per GPS fix | What the device actually experienced: GPS quality, data-link health, beacon proximity/RSSI |

Observed telemetry (`rf_telemetry.py`) is attached to the route export (`trailsignal.route-export.v2`), summarized
(`trailsignal.rf-summary.v1`), shown in the report, and used as an optional certification gate.

## Per-point `rf` block

Optional; absent for v1 exports and clients that do not instrument RF.

| Key | Meaning |
| --- | --- |
| `is_connected`, `network_type`, `cellular_generation` | Reachability and technology (`2g`..`5g`, wifi, ...). Handoffs are counted when technology changes. |
| `link_latency_ms` | Round-trip time of an API health probe, a portable proxy for data-link quality. |
| `link_score` | 0-1 heuristic from connectivity, technology and latency. |
| `altitude_accuracy_m`, `heading_deg`, `mocked_location` | GPS context; mocked samples are counted. |
| `beacon_id`, `beacon_kind`, `beacon_distance_m`, `beacon_bearing_deg` | Nearest beacon (waypoint). Kind is `virtual` or `planned-physical`. |
| `beacon_rssi_dbm`, `beacon_rssi_source` | RSSI at that distance; source is `modeled` or `measured`. |

`beacons` on the export lists the sites (`id`, `latitude`, `longitude`, `kind`), taken from the API's
`/api/routes/:id/signal-analysis` `waypointSummary.perWaypoint` when available.

## Reading RF telemetry from the Driving API

`export-from-api` / `analyze-api` / `certify-api-route` read three API resources for a run and merge them into the route export:

| API resource | Becomes |
| --- | --- |
| `GET /api/routes/:id/rf-telemetry?effective=1` (relational `routeRfSamples`; measured beats simulated per GPS sample) | per-point `rf` block incl. `cellular_rssi_dbm`, `snr_db`, and **`rf_source`** (`simulated`/`measured`) |
| `GET /api/routes/:id/checkpoints` (default 10 per run) | `checkpoints` + an "RF by checkpoint leg" report table |
| `GET /api/routes/:id/signal-analysis` | `beacons` |

The table is authoritative over any `rf` block embedded in the route's coords, and every resource is optional (older APIs degrade gracefully). Provenance is carried end to end: `rf_summary.provenance.label` is `simulated`, `measured`, `mixed` or `device`, the report states it, and certification records it as `rfDataSource`. Beacon RSSI from a `simulated` row is marked `modeled`, from a `measured` row `measured`.

Real excerpt from `analyze-api` on a legacy run backfilled with simulated RF (732 samples):

```jsonc
// route_export.json: points[100]
{ "index": 100, "gps_accuracy_m": 3.2,
  "rf": { "is_connected": true, "network_type": "cellular", "cellular_generation": "4g",
          "link_latency_ms": 118.0, "link_score": 0.78,
          "cellular_rssi_dbm": -83.9, "snr_db": 18.7,
          "beacon_id": "wp_1", "beacon_distance_m": 4794.9, "beacon_rssi_dbm": -106.2,
          "beacon_rssi_source": "modeled", "rf_source": "simulated" } }

// results.json: rf_summary
{ "provenance": { "label": "simulated", "sampleCounts": { "simulated": 732 } },
  "link": { "availability": 0.939, "latencyP95Ms": 233.0, "cellularRssiMinDbm": -118.0,
            "cellularRssiMeanDbm": -94.7, "snrMeanDb": 10.6, "handoffs": 72 },
  "checkpoints": [ { "seq": 3, "label": "CP 3", "samples": 72, "sources": ["simulated"],
                     "minCellularRssiDbm": -117.8, "meanLatencyMs": 207.0,
                     "bestBeaconRssiDbm": -104.6, "disconnectedSamples": 3 } ],
  "health": { "score": 83, "label": "Strong" } }

// results.json: route_export.assumptions (last)
"RF telemetry for 732 GPS samples was read from the API RF table (sources: simulated); simulated rows are synthetic, not field measurements."
```

To analyze real hardware data, POST samples with `source: "measured"` and an `instrumentId` to `/api/routes/:id/rf-telemetry`; the next TrailSignal run picks them up automatically and the provenance flips to `measured` (or `mixed`).

## Measurement criteria

- **Link availability**: share of link samples that are connected with a non-zero link score.
- **Dead zone**: at least 3 consecutive samples with `link_score < 0.35` or disconnected.
- **Beacon margin**: peak RSSI per beacon minus receiver sensitivity (default -100 dBm). A site is placeable when
  its peak margin is at least 10 dB.
- **Path-loss fit**: least-squares `RSSI = ref - 10 n log10(d)`; the fitted exponent `n` is compared with the
  modeled 2.2 so real measurements can recalibrate the model.
- **RF health**: 0-100 (link availability 40%, latency 25%, GPS p95 accuracy 35%).

### Certification gates (`trailsignal.cert.v2`)

Only when RF telemetry is present. Observed RF may **downgrade** a pass to `needs_review`, never promote or
override a failure:

- link availability below 80%,
- p95 probe latency above 1500 ms,
- minimum beacon margin below 6 dB.

Runs without RF data keep `trailsignal.cert.v1` behaviour.

## Honesty about what is measured

- Phones expose network type and generation, not raw RSRP/RSRQ, so latency and connectivity stand in for cellular
  quality.
- Beacon RSSI from the app is **modeled** (log-distance, 433.92 MHz, exponent 2.2, 0 dBm tx) unless a real receiver
  supplies `measured` values. Reports flag the source; modeled values are not field measurements.
- The waypoint reached/missed decision stays GPS-based so GPS and beacon subsystems remain independent.

## Physical-beacon placement workflow

1. In the app's trail creator, enable *plan physical beacons* and drop waypoints at candidate sites.
2. Drive the trail; the run records distance/RSSI to each site.
3. Run `certify-api-route`; the report's *Beacon placement viability* table flags sites below the margin.
4. Move or boost flagged sites, replace modeled RSSI with receiver readings (`beacon_rssi_source: "measured"`),
   and repeat to compare the fitted path-loss exponent against the model.
