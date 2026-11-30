# TrailSignal Simulation Templates

These templates are intended to quickly configure realistic route-signal experiments while keeping assumptions explicit.

## Purpose

- Accelerate repeatable detector evaluations
- Align route context with likely signal/interference conditions
- Provide transparent criteria for certification and operator review

## Core measurement fields

Across templates, evaluate at minimum:

- `detectionRate`
- `falseAlarmRate`
- `missRate`
- `firstDetectionLatencyS`
- `availableFrames` / `unavailableFrames`
- waypoint coverage metrics (`coverageRate`, reached/missed)

## Template catalog

## 1) Urban canyon (multipath + intermittent occlusion)

**Use when:** dense downtown routes, tall structures, frequent reflection/fade.

Suggested emphasis:

- tighter false-alarm tolerance
- explicit unavailable-frame accounting during known occlusion intervals
- more spectral snapshots around rapid state transitions

Command pattern:

```bash
python -m trailsignal analyze-api --api-base http://localhost:3000 --route-id <ROUTE_ID> --output-dir artifacts/urban-canyon/<ROUTE_ID>
```

## 2) Suburban commuter (mixed LOS / moderate interference)

**Use when:** mixed residential/commercial routes, moderate speed variation.

Suggested emphasis:

- balanced detection vs false-alarm thresholds
- waypoint coverage as consistency indicator across repeated runs
- compare `energy-fast` and `tone-smooth` tradeoffs on same export

Command pattern:

```bash
python -m trailsignal certify-api-route --api-base http://localhost:3000 --token <JWT> --route-id <ROUTE_ID> --output-dir artifacts/suburban/<ROUTE_ID>
```

## 3) Rural sparse-signal (long low-SNR stretches)

**Use when:** open terrain, weak beacon windows, limited interference.

Suggested emphasis:

- latency-to-first-detection sensitivity
- miss-rate tracking in low-SNR segments
- robust assumptions for estimated timing if per-point timestamps are incomplete

Command pattern:

```bash
python -m trailsignal export-from-api --api-base http://localhost:3000 --route-id <ROUTE_ID> --output artifacts/rural/<ROUTE_ID>/route_export.json
python -m trailsignal analyze-export --input artifacts/rural/<ROUTE_ID>/route_export.json --output-dir artifacts/rural/<ROUTE_ID>/analysis
```

## Protocol notes

- Keep detector comparisons on identical observation streams.
- Preserve timing provenance (`observed` vs `estimated`) in outputs.
- Treat unavailable frames as separate accounting, not implicit misses.
- Publish assumptions with every certification payload.

## Operational recommendation

For production-like app/API integration, run TrailSignal in an asynchronous API worker queue and expose hosted report URLs to the app. This preserves UX responsiveness while maintaining auditable analysis artifacts.
