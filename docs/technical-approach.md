# Technical approach

This document describes the methods that are implemented today and separates them from work that remains experimental or offline-only. The common feature and model contract is [`shared/config/feature_spec.json`](../shared/config/feature_spec.json).

## Data synchronization and input contract

The ML pipeline loads paired IO-VNBD smartphone and vehicle CSV files, fits the phone-to-vehicle clock offset, and continuously interpolates onto a 10 Hz timeline. The current tracked replay is the recording-disjoint Driver A S3c drive. An interpolation gap over 0.25 s invalidates a window instead of being silently bridged.

The model contract is a 2-second window with 20 samples and nine channels:

```text
[linear acceleration forward/right/down,
 gyro forward/right/down,
 normalized magnetic direction forward/right/down]
```

The training split alone provides channel-wise z-score statistics. Sliding-window train/validation/test partitions are temporal, with a 1.8-second purge around boundaries to avoid shared raw IMU samples crossing a split.

## Mount calibration

Implementation: [`ml/src/idr_ml/calibration.py`](../ml/src/idr_ml/calibration.py) and the live preprocessor in [`mobile/lib/services/imu_preprocessor.dart`](../mobile/lib/services/imu_preprocessor.dart).

Static calibration selects low-speed samples with plausible gravity magnitude and solves a shortest rotation from measured phone gravity to vehicle down. This gives roll and pitch but cannot identify yaw. Dynamic calibration selects reliable turning segments and fits the remaining yaw by aligning gravity-compensated phone acceleration with vehicle kinematics:

```math
a_vehicle = R_body_to_vehicle (a_phone - g_phone)

a_reference = [d(speed)/dt, speed × yaw_rate]
```

The yaw offset is the weighted 2-D alignment that best maps the first vector to the second. Compass heading is retained as a diagnostic, not the yaw source, because vehicle interiors can disturb it. The live implementation treats the mount as usable as soon as gravity is levelled and assumes zero mount yaw (the levelled phone x-axis is forward) until a fit is available. It fits the yaw from GNSS turn observations (speed of at least 2 m/s, accuracy of 20 m or better, turn rate of at least 0.03 rad/s) and replaces the zero yaw once the fit's agreement reaches 0.20. The reported mount confidence is a fixed 0.85 once gravity is known and a fixed 0.95 after a yaw fit is accepted; it does not reflect calibration duration or heading coverage. Later disagreement triggers a short motion-anomaly cooldown.

## IMU preprocessing and motion safeguards

Raw acceleration is gravity-compensated and rotated into the vehicle frame. Gyroscope samples update attitude over time; magnetometer vectors are normalized before entering the model. The live runtime uses a complementary attitude/preprocessing path rather than treating the phone's `z` axis as vehicle yaw.

[`mobile/lib/services/motion_gate.dart`](../mobile/lib/services/motion_gate.dart) applies stationary, shock-cooldown, out-of-distribution, freshness, mount, and GNSS-confirmed-motion gates. A rejected speed is held at zero; it is never clipped to a seemingly believable value. Current negative-motion tooling prepares labelled parked/idle, bump, handheld-shake, and mount-shift field logs, but the repository does not yet contain multi-device labelled negative data or a retrained classifier.

## Velocity model

Implementation: [`ml/src/idr_ml/velocity_model.py`](../ml/src/idr_ml/velocity_model.py).

`TinyVelocityCNN` is a 961-parameter 1-D CNN:

```text
9 × 20 IMU window
  → Conv1d(9, 16, kernel 5) + ReLU
  → grouped Conv1d(16, 16, kernel 3) + ReLU
  → temporal average
  → Linear(16, 1) + sigmoid-bounded forward-speed prior
```

It emits a scalar forward-speed prior in m/s, not global east/north velocity,
and is structurally bounded to 0–45 m/s. The v2 corpus uses independent
IO-VNBD Driver A recordings and a quality-audited STRIDE phone session with
recording-disjoint validation/evaluation. The raw IMU-only prior must not be
treated as a speedometer: in steady motion absolute speed is not observable
from accelerometer/gyro data alone. Once GNSS speed is available, the live state is
anchored to the latest measured GNSS speed, integrates vehicle-frame forward
acceleration, and uses only a bounded CNN *change* as a residual; a persistent
model prediction cannot pull an anchored speed toward itself. Before any GNSS
speed anchor exists, the state is seeded from a trusted CNN output (or zero). The compact model is exported as TFLite
and ONNX with parity checks and hash-bound manifests. Exact corpus and current
metrics are in [the v2 training record](model-training-v2.md).

## Dead reckoning and non-holonomic constraint

Implementation: [`ml/src/idr_ml/dead_reckoning.py`](../ml/src/idr_ml/dead_reckoning.py).

The integrator starts from a GNSS-aided state at the blackout boundary. It uses calibrated vehicle-frame yaw rate and either classical forward acceleration or learned scalar speed. The NHC explicitly sets lateral and vertical vehicle velocity to zero:

```math
heading[k] = heading[k-1] + (gyro_z[k] - bias_z) Δt
distance[k] = 0.5 (speed[k-1] + speed[k]) Δt
east[k]  = east[k-1]  + distance[k] sin(heading[k])
north[k] = north[k-1] + distance[k] cos(heading[k])
v_vehicle = [forward_speed, 0, 0]
```

This prevents bumps or mount shake from being treated as side-slip or vertical
travel. The current runtime-equivalent 59.9-second replay ends at 94.88 m over
1,867.62 m (5.08% drift) while using the deployable ONNX artifact and the same
bounded GNSS-anchored speed state as the mobile runtime.

## Map matching

Implementation: [`ml/src/idr_ml/map_matching.py`](../ml/src/idr_ml/map_matching.py); policy: [`docs/safety/map-matching.md`](safety/map-matching.md).

The offline matcher constructs road candidates, scores them with a hidden-Markov/Viterbi path, and then applies a fail-closed gate. A point is accepted only when it is within 20 m of an eligible road, is at least 8 m clearer than a different nearby way, and—when heading/speed are reliable—agrees within 45 degrees. Rejected points remain raw DR coordinates and carry a rejection reason; they are never snapped to a plausible but wrong road.

On the tracked offline replay, 282 of 600 points were safely accepted and trajectory RMSE changed from 31.73 m to 31.64 m. This HMM matcher is offline-only; the mobile app uses a simpler fail-closed local segment matcher (with one known gap when it keeps the previously matched road; see the [map-matching policy](safety/map-matching.md#mobile-runtime-policy)), and no matcher is integrated on the edge path.

## GNSS-assisted fusion and switching

Implementation: [`ml/src/idr_ml/fusion.py`](../ml/src/idr_ml/fusion.py), [`ml/src/idr_ml/mode_switch.py`](../ml/src/idr_ml/mode_switch.py), and [`mobile/lib/services/live_idr_engine.dart`](../mobile/lib/services/live_idr_engine.dart).

The current offline fusion is a GNSS-anchored inertial replay, not an Unscented Kalman Filter. It starts at the final pre-outage GNSS speed/course, integrates vehicle-frame acceleration and yaw, and admits only a bounded model rate correction. The held-out replay measures the same equations used by the mobile speed filter; it does not claim a complete live measurement-update filter.

The mobile runtime uses an acquiring state, GNSS-aided state, dead reckoning,
and a 500 ms reacquisition blend. It requires a current good fix after an
outage before blending back, preventing a cached pre-loss fix from causing a
jump. Flutter's Android `bestForNavigation` stream is the primary source and a
native raw-GPS stream is supplemental. A valid current fix up to 100 m
accuracy is accepted: it maintains navigation availability and updates the
position origin, the speed anchor when it reports a valid measured speed, and
the heading when its course is usable. Fixes worse
than 25 m are flagged as degraded, and mount-yaw calibration uses only fixes of
20 m or better. Receipt heartbeats plus physical fix age avoid
declaring loss just because Android repeats a stationary timestamp; backwards
timestamps and implausible jumps are still rejected.

## Mobile and edge deployment

The Flutter app loads `mobile/assets/models/velocity_cnn.tflite` through
`tflite_flutter`. Its 10 Hz ticker publishes only real sensor/location data and
exposes confidence and live diagnostics in Developer Mode, including when no
valid map coordinate exists. Flutter's navigation stream is primary, and a
native Android GPS-provider channel supplies supplemental provider-backed
observations with measurement flags. Physical results still require a mounted
drive before they can be represented as a validated navigation claim. The Python edge reference in [`edge/python`](../edge/python)
validates input frames, resamples 100/200 Hz input into the shared 10 Hz model
window, and runs the ONNX model. The current export benchmark achieved about
2,763 velocity inferences/s while fed a 200 Hz stream; it is not yet a complete
high-rate edge INS/fusion/map-matching engine.

## Validation boundary

The reproducible evidence is an offline IO-VNBD held-out replay. A real fixed-mount car drive is required to validate device update rate, transition latency, cross-phone/mount robustness, and real GNSS blackout drift. The field protocol and evaluator are in [`docs/validation/real-world-validation.md`](validation/real-world-validation.md).
