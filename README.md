# MERIDIAN

Intelligent dead reckoning for GPS-denied road navigation on a phone and a portable edge runtime.

MERIDIAN keeps a road vehicle's position estimate going when GNSS drops out, using the phone's own IMU without an OBD-II or wheel-speed connection. It combines mount calibration, gravity-compensated vehicle-frame IMU features, a small learned velocity prior, forward-only non-holonomic dead reckoning, a fail-closed road-map constraint, and GNSS-aided mode switching. The same model contract serves a Flutter Android app (TFLite) and a Python ONNX Runtime edge reference.

- [Contributing guide](CONTRIBUTING.md)
- [Architecture](docs/architecture/ARCHITECTURE.md) and [technical approach](docs/technical-approach.md)
- [Capability status](docs/capability-status.md): what is implemented, partial, or pending
- [Benchmark plots and metrics](docs/benchmarks/README.md)
- [Map-matching safety policy](docs/safety/map-matching.md)

## Project status

MERIDIAN has a reproducible offline benchmark, a working Android app, and a portable velocity-inference reference. It has **not** yet been validated on a real fixed-mount drive, so no number in this repository is a road-use claim.

| Capability | Implementation and current boundary |
| --- | --- |
| Mount calibration | Gravity levelling gives pitch and roll immediately. Vehicle yaw rate is the gyro rate about gravity ($\vec{\omega} \cdot \hat{g}$), which does not depend on how the phone sits in the mount. The phone-to-vehicle **yaw offset** is fitted from GNSS speed and course during turns; until that fit, the app assumes zero mount yaw, so forward acceleration and the model input come from the levelled phone x-axis rather than the true vehicle forward axis. |
| Speed from the IMU without OBD-II | A 961-parameter TinyVelocityCNN reads 2-second, 9-channel vehicle-frame IMU windows and outputs a forward-speed prior bounded to 0–45 m/s. Once GNSS speed is available, the speed state is anchored to it and the model may apply only a bounded rate correction. With no GNSS speed anchor, the state starts from the model's output (or zero) and integrates forward acceleration. Stationary rest clamps speed to zero (ZUPT). |
| Dead reckoning with vehicle constraints | Forward-only NHC integration: lateral and vertical vehicle velocity are held at zero. |
| Map matching | The app caches nearby OpenStreetMap road geometry (Overpass API) while GNSS is valid and applies a fail-closed distance, ambiguity and heading gate (heading checked at 1.5 m/s or faster) to dead-reckoning predictions only, with one known gap when it keeps the previously matched road (see [the map-matching policy](docs/safety/map-matching.md#mobile-runtime-policy)). Raw GNSS is never snapped. The HMM/Viterbi matcher is offline-only. |
| GNSS + INS fusion | GNSS-anchored inertial integration with quality-gated fixes. A live EKF/UKF measurement update is **pending**. |
| GNSS loss and recovery | GNSS-aided, dead-reckoning, and a 500 ms reacquisition blend. Before the first GNSS fix (≤100 m accuracy) is accepted there is no dead-reckoning origin: the map may show only a display-only pin from the last-known or current location. If Android location is off, the app stays in its acquiring state with speed held at zero; if the in-app GNSS-outage control is switched on before any fix, speed and heading propagate but there is still no position. Physical switch latency is **not yet measured**. |
| Navigation UI | Flutter map, route controls, GPS-lost state, Developer Mode telemetry, confidence display, and a trip recorder for field validation. |
| Edge runtime | `edge/python` runs the ONNX model on validated 100/200 Hz external IMU streams. `edge/cpp` is only an uncompiled integration seam; there is no finished high-rate edge navigation engine. |

Other engineering in the repository:

- Every live velocity prediction carries a continuous confidence value and an explanatory reason.
- The replay pipeline guards against timestamp misalignment, source gaps, calibration leakage, mixed model artifacts, and overlapping train/test windows.
- Model manifests record the hashes of the model, normalization and feature-spec files. The Stage 12 evaluator refuses a pair that does not match its manifest; the mobile app and edge runtime do not yet verify these hashes when loading.
- Tooling exists to collect and prepare negative-motion examples (parked/idle, bump, handheld shake, mount shift). These have **not** yet been collected across devices or used for training.
- The current model is trained on quality-audited IO-VNBD Driver A recordings plus one STRIDE phone session; the benchmark below uses a recording held out from training.

## Held-out benchmark results

The tracked Stage 12 replay masks GNSS for 59.9 seconds in the recording-disjoint IO-VNBD Driver A S3c evaluation drive. It uses the current `runtime_equivalent_kinematic_vehicle_frame_v2` feature contract, pre-outage-only mount calibration (first 300 seconds), the last GNSS-aided speed/course at loss, and no ground-truth labels in the blackout model input or inertial propagation.

| Method | Distance | Endpoint error | Drift | Update rate |
| --- | ---: | ---: | ---: | ---: |
| Forward-acceleration INS | 1,867.62 m | 96.34 m | 5.16% | 10 Hz |
| AI-assisted GNSS-anchored INS | 1,867.62 m | 94.88 m | **5.08%** | 10 Hz |

The 5.08% result is below the project's 10% offline drift gate, which the Stage 12 evaluator enforces. Its [position trajectory](docs/benchmarks/iovnbd-driver-a-s3c-stage12/position_plot.svg), [speed tracking plot](docs/benchmarks/iovnbd-driver-a-s3c-stage12/speed_tracking_plot.svg), [drift-versus-distance plot](docs/benchmarks/iovnbd-driver-a-s3c-stage12/drift_vs_distance_plot.svg), [metrics](docs/benchmarks/iovnbd-driver-a-s3c-stage12/metrics.csv), and [trajectory](docs/benchmarks/iovnbd-driver-a-s3c-stage12/trajectory.csv) are tracked together with reproduction steps in [the benchmark index](docs/benchmarks/README.md). See [the v2 training record](docs/model-training-v2.md) for the deployed artifact's data, bounds, and recording-disjoint raw-prior result. It is one held-out recording: it does not establish lane-level accuracy, performance on every phone, or performance in real tunnels. A fixed-mount real-car blackout, mobile update-rate measurement, and physical transition-latency measurement are still required; no offline result should be treated as a road-use claim.

![Ground truth and dead-reckoning trajectory](docs/benchmarks/iovnbd-driver-a-s3c-stage12/position_plot.svg)

![Ground-truth and AI-assisted speed](docs/benchmarks/iovnbd-driver-a-s3c-stage12/speed_tracking_plot.svg)

![Cumulative drift against the 10% gate](docs/benchmarks/iovnbd-driver-a-s3c-stage12/drift_vs_distance_plot.svg)

See [detailed test results](docs/test-results.md), [the technical approach](docs/technical-approach.md), and [the capability status](docs/capability-status.md).

## Screenshots

Screenshots of active navigation, GNSS blackout handling, and Developer Mode are in [`assets/screenshots/`](assets/screenshots/README.md). They illustrate the interface only; the measured navigation evidence is in [the benchmark index](docs/benchmarks/README.md).

## Architecture

```mermaid
flowchart LR
  phone[Phone IMU + GNSS] --> mobile[Flutter mobile runtime]
  phone --> ingest[IO-VNBD ingestion and replay]
  ingest --> calibration[Mount calibration]
  calibration --> features[Shared vehicle-frame features]
  features --> velocity[TinyVelocityCNN speed estimate]
  velocity --> dr[Forward-only NHC dead reckoning]
  dr --> matcher[Fail-closed OSM map matcher]
  dr --> fusion[GNSS-aided fusion / mode switch]
  fusion --> mobile
  features --> edge[Python ONNX edge reference]
  shared[shared/ contracts + model manifests] --> mobile
  shared --> edge
  shared --> velocity
```

## Tech stack

- Flutter/Dart: `sensors_plus`, `geolocator`, `flutter_map` (with `flutter_map_cache`), `latlong2`, `provider`, `tflite_flutter`, and `path_provider`; see [`mobile/pubspec.yaml`](mobile/pubspec.yaml).
- Python: NumPy, pandas, PyTorch, ONNX, ONNX Runtime, and optional matplotlib/scikit-learn tooling.
- Models: PyTorch training; TFLite for mobile and ONNX for the portable edge reference.
- Maps: OpenStreetMap raster tiles and nearby road geometry from the Overpass API, both cached by the mobile runtime; an offline HMM/Viterbi matcher is retained for evaluation.
- Contracts: JSON feature specification, telemetry schema, and hash-bound model manifests under `shared/`.

## Datasets and map data

- [IO-VNBD](https://github.com/onyekpeu/IO-VNBD) — public phone/vehicle records used for timestamp synchronization, mount calibration, velocity training, and the tracked Driver A S3c replay. Raw data is downloaded locally and is not committed.
- [STRIDE](https://doi.org/10.6084/m9.figshare.25460755.v4) — CC BY 4.0 smartphone road-safety recordings used as secondary training-domain supervision for the v2 velocity model. Raw data is downloaded locally and is not committed.
- [OpenStreetMap](https://www.openstreetmap.org/copyright) — road-map source used by the offline matcher, cached mobile road geometry, and mobile map tiles. The app keeps OpenStreetMap attribution visible in every build.

See [third-party notices](docs/third-party-notices.md) for upstream data, map, and dependency attribution boundaries.

## Repository structure

```text
MERIDIAN/
├── mobile/              Flutter app, live sensor bridge, TFLite inference, UI tests
├── ml/                  IO-VNBD ingestion, training, replay, exports, evaluation
├── edge/                Verified Python ONNX Runtime reference and C++ integration seam
├── shared/              Feature contract, telemetry/model schemas, portable models
├── assets/
│   └── screenshots/     App screenshots
├── docs/
│   ├── architecture/    System architecture
│   ├── benchmarks/      Tracked IO-VNBD position plot, metrics, trajectory
│   ├── design/          UI design reference material
│   ├── validation/      Real-world drive protocol
│   └── safety/          Map-matching safety policy
├── CONTRIBUTING.md
├── README.md
├── LICENSE
└── .gitignore
```

## Setup and running

[CONTRIBUTING.md](CONTRIBUTING.md) has the full development setup and the checks CI runs. In short:

### Flutter mobile app

Use Flutter 3.47.2 (the version CI uses) with an Android device or emulator:

```bash
cd mobile
flutter pub get
flutter analyze
flutter test
flutter run
```

Grant location permission on first run and mount the phone firmly. Dead reckoning has no origin until the first GNSS fix is accepted, and the mount yaw is fitted only after GNSS-observed turns (see [Project status](#project-status)). The [demonstration and deployment guide](docs/demo-and-deployment.md) walks through the app, the outage simulator, and the trip recorder.

### Python ML pipeline and edge reference

Use Python 3.11–3.14 (CI uses 3.13). The pinned PyTorch (2.9.1, needed only by `ml/tests/test_velocity_model.py` and training) has wheels for Python 3.10–3.14 on Linux (x86_64, aarch64), Windows x64 and Apple Silicon macOS; there are none for Intel Macs or Python 3.15+. On those, run the Python checks in a Linux container or VM; contract validation, the edge tests and the other ML tests do not need PyTorch. From the repository root:

```bash
python -m venv .venv
```

Activate it with the command for your shell before installing anything:

| Shell | Command |
| --- | --- |
| macOS/Linux | `source .venv/bin/activate` |
| Windows Git Bash | `source .venv/Scripts/activate` |
| Windows PowerShell | `.venv\Scripts\Activate.ps1` |

Then install the packages:

```bash
python -m pip install --upgrade pip
python -m pip install --index-url https://download.pytorch.org/whl/cpu "torch==2.9.1"
python -m pip install -e ./ml -e ./edge/python
python -m idr_ml.validate_contract
python -m unittest discover -s ml/tests -v
python -m unittest discover -s edge/python/tests -v
```

### Reproduce the benchmark

The benchmark needs only the public IO-VNBD Driver A S3c pair, which the fetch script downloads:

```bash
python ml/scripts/fetch_iovnbd_subset.py --recording driver-a-s3c
python ml/scripts/stage12_evaluate.py
```

Stage 12 evaluates the tracked ONNX model and rewrites the evidence in `docs/benchmarks/iovnbd-driver-a-s3c-stage12/`. It exits non-zero if drift reaches 10%. See [the benchmark index](docs/benchmarks/README.md).

Retraining the model needs further IO-VNBD recordings and STRIDE data that no script downloads yet, the extra packages in `ml/requirements.txt`, and TensorFlow for the TFLite export. See [`ml/README.md`](ml/README.md) and [the v2 training record](docs/model-training-v2.md).

### Edge reference runtime

The verified edge runtime is the Python ONNX Runtime velocity-inference reference in `edge/python`; `edge/cpp` is an integration seam, not a compiled navigation engine. See [edge/README.md](edge/README.md) for its input contract.

## License

This repository is licensed under the [MIT License](LICENSE).
