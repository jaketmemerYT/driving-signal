# TrailSignal RF Test Bench

TrailSignal is a route-based RF experiment bench built to work alongside the Driving projects:

- App: [driving-mvp-app](https://github.com/jaketmemerYT/driving-mvp-app)
- API: [driving-mvp-api](https://github.com/jaketmemerYT/driving-mvp-api)

## Why I built this

Using radios and GPS in search and rescue made me interested in why reception changes outdoors. I already had a route-recording app, so I built a Python tool to replay signal conditions and compare detection methods.

This repository is an educational RF measurement simulation project focused on route-based detector evaluation for driving scenarios. It does not identify signal ownership/intent and does not provide transmission or intervention functions.

## End-to-end workflow

```mermaid
flowchart TD
  App["driving-mvp-app"] --> API["driving-mvp-api"]
  API --> Export["trailsignal export-from-api"]
  Export --> Contract["route-export v1 JSON"]
  Contract --> Analyze["trailsignal analyze-export/analyze-api"]
  Analyze --> IQ["Synthetic baseband I/Q frames"]
  IQ --> Compare["energy-fast vs tone-smooth detectors"]
  Compare --> Report["Offline HTML report + JSON metrics"]
  Compare --> Cert["Certification summary<br/>pass/needs_review/fail"]
  Cert --> Publish["trailsignal certify-api-route"]
  Publish --> API
```

## Runtime integration modes

TrailSignal supports both operator-driven and app-driven invocation models:

1. **Manual operator run (today):** execute CLI commands against a selected route id and publish certification.
2. **Async API worker (recommended):** `driving-mvp-api` queues route analysis jobs; a worker invokes TrailSignal and writes report + certification metadata back to the API.
3. **Auto-on-run-complete (optional):** API can enqueue analysis immediately after route completion (`TRAILSIGNAL_AUTO_QUEUE=true`).

In all modes, app surfaces badges/metrics by reading API endpoints; the app does not run Python locally.

## What this project does

1. Exports a route/run contract (`trailsignal.route-export.v1`) from the existing Driving API.
2. Replays a synthetic RF encounter over the route:
   - weak beacon,
   - temporary fade region,
   - stronger nearby-frequency interferer,
   - optional receiver-unavailable interval.
3. Generates synthetic complex I/Q frame observations.
4. Compares two detector configurations on the same observations:
   - `energy-fast` (faster, noisier),
   - `tone-smooth` (smoother, typically fewer false alarms).
5. Builds adaptive waypoint clusters from strong route samples using route-distance-aware spacing and computes waypoint coverage.
6. Produces:
   - offline HTML report,
   - machine-readable JSON metrics/provenance,
   - route certification summary for app/API badge rendering.

## Route export contract

Schema: `trailsignal.route-export.v2` (v1 exports are still accepted)

Contract fields include:

- run/trail context (`id`, `trail_id`, `duration_s`, etc.),
- ordered point sequence (`latitude`, `longitude`, `speed_mps`, `timestamp_s`),
- optional per-point observed RF telemetry (`rf`: link/network, latency, beacon distance and RSSI, `rf_source` simulated/measured), a `beacons` list and run `checkpoints`, read from the API's RF table; see [docs/RF_TELEMETRY.md](docs/RF_TELEMETRY.md) for the contract and a real excerpt,
- timing provenance (`timing_mode`: observed vs estimated),
- explicit assumptions carried into analysis output.

If API route points have no per-point timestamps, TrailSignal estimates timing from run duration with uniform spacing and records that assumption in the report.

## Installation

```bash
cd C:\Users\jaket\driving-signal
python -m venv .venv
.venv\Scripts\activate
pip install -e . pytest
```

## Commands

### 1) Clean-install synthetic demo (no private data, no hardware)

```bash
python -m trailsignal run-synthetic-demo --output-dir artifacts\synthetic-demo
```

Outputs:

- `artifacts\synthetic-demo\report.html`
- `artifacts\synthetic-demo\results.json`
- `artifacts\synthetic-demo\route_export.json`
- sanitized contract example in source control: `examples\route_export_v1.synthetic.json`

### 2) Export from existing Driving API

```bash
python -m trailsignal export-from-api --api-base http://localhost:3000 --output artifacts\route_export.json
```

Optional:

- `--route-id <id>` to pin a specific run,
- `--trail-id <id>` to filter latest run by trail,
- `--timing-mode force_estimated` to force modeled timing.

### 3) Analyze a real API export

```bash
python -m trailsignal analyze-export --input artifacts\route_export.json --output-dir artifacts\analysis
```

### 4) Export + analyze in one command

```bash
python -m trailsignal analyze-api --api-base http://localhost:3000 --output-dir artifacts\analysis
```

### 5) Export + analyze + publish certification to API

```bash
python -m trailsignal certify-api-route --api-base http://localhost:3000 --token <auth_token> --output-dir artifacts\certification
```

This command posts detector-derived certification metadata to `POST /api/routes/:routeId/certification`, which the app later displays as a route badge and summary.

When route points include `accuracy` or `signalScore` samples from the app tracker, TrailSignal includes waypoint coverage outcomes in strict certification decisions.

## Scientific assumptions and boundaries

- Baseband frequency offsets are relative to a center-frequency metadata field (not absolute spectrum occupancy claims).
- Amplitude/power units are relative simulation units.
- Propagation/fading/interference are modeled assumptions and are reported as such.
- Detector outputs come only from observations, never from ground-truth labels.
- `receiver_available=false` frames are excluded from detection/miss/false-alarm denominators and reported separately.
- Randomness is seeded (`ScenarioConfig.random_seed`) for reproducibility.

## Report content

The HTML report links RF findings back to route and time with:

- route and beacon context,
- state timeline (beacon/interferer/availability/detections),
- quantitative detector tradeoff table,
- representative spectral snapshots,
- assumptions, provenance, and limitations.

## Evaluation protocol and criteria

Current certification framing balances detection quality with route-operational realism:

- **Detection quality:** `detectionRate`, `falseAlarmRate`, `missRate`
- **Response speed:** `firstDetectionLatencyS`
- **Data quality accounting:** `availableFrames` vs `unavailableFrames`
- **Route conformance overlays:** waypoint coverage summary + drift status (stored separately in API)

Decision bands (`pass`, `needs_review`, `fail`) are encoded in `src/trailsignal/certification.py` and can be tuned while preserving report provenance and assumptions.

For simulation templates and parameter sets (urban canyon, suburban commuter, rural sparse signal), see [docs/SIMULATION_TEMPLATES.md](./docs/SIMULATION_TEMPLATES.md).

## RF concepts this bench demonstrates

- complex baseband I/Q frame generation,
- FFT-based energy detection,
- simple matched-tone correlation detection,
- first-detection latency, miss rate, and false-alarm rate under shared observations,
- careful treatment of unavailable data versus active-but-missed signal.

## Verification

Run:

```bash
pytest -q
```

This includes:

- reproducibility checks,
- detector-behavior checks,
- schema round-trip checks,
- CLI/report smoke test.

## Implemented experiment findings (current synthetic baseline)

With the default seeded scenario (`random_seed=20261128`), the generated synthetic report currently shows:

- `energy-fast`: high detection with measurable false alarms during target-absent interferer intervals.
- `tone-smooth`: slightly lower or equal detection with lower false-alarm behavior in most runs.

Use the generated `results.json` for exact values from your run, since route length and available frames affect denominators.

## Future measurement path

The analysis boundary is observation-driven: future adapters can ingest measured receiver observations (from supported instruments or capture workflows) without replacing evaluation/reporting logic. This repository does **not** claim a working hardware adapter yet.

## AI assistance

This codebase was developed with AI assistance and then validated through deterministic tests and reproducible runs in this workspace.
