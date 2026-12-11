# Demonstration and deployment

How to build and run MERIDIAN's Android app, the edge reference, and the offline evaluator, and how to demonstrate GNSS-loss handling safely.

## Components

| Component | Role |
| --- | --- |
| Android application | GNSS-aided navigation, dead-reckoning state, recovery state, live telemetry, confidence, and trip recording. |
| TFLite model | Local velocity inference from the smartphone IMU window. |
| ONNX edge reference | Portable external-IMU inference path with the same feature contract. |
| Stage 12 evaluator | Regenerates the IO-VNBD position plot, speed plot, drift plot, metrics, and trajectory. |

## Android app

1. Build and install the app from `mobile/` (commands below), or install a release APK built from it.
2. Grant location permission when prompted.
3. Mount the phone securely before relying on calibration or dead reckoning.
4. Start outdoors so the app can accept a GNSS fix. Until one is accepted the map shows at most a display-only location pin and dead reckoning has no origin; the mount yaw is fitted only after GNSS-observed turns.
5. Confirm that the map displays `© OpenStreetMap contributors` and that sensor data appears in Developer Mode.

```bash
cd mobile
flutter pub get
flutter analyze
flutter test
flutter build apk --release
# install on a USB-connected device (adb is in the Android SDK platform-tools)
adb install -r build/app/outputs/flutter-apk/app-release.apk
```

The Android manifest declares `HIGH_SAMPLING_RATE_SENSORS` so Android 12 and later do not apply the default sensor-rate throttle. The release APK is non-debuggable. Public distribution needs a project-owned release signing key rather than a local development key.

## Demonstrating the app

1. Open MERIDIAN and allow GNSS acquisition. The navigation screen shows accuracy, speed, heading, and the position marker.
2. Open Developer Mode to see the live accelerometer, gyroscope, GNSS, confidence, and calibration indicators.
3. With a secure fixed mount and good GNSS, let the app reach an aided state.
4. Start a trip recording in Developer Mode. The recorder only captures samples and events while it is running, so start it before the outage.
5. Use the Developer Mode GNSS-outage control to switch to dead reckoning. The physical GNSS reference stays comparison-only and does not feed the displayed prediction while aiding is disabled.
6. Re-enable aiding to see the 500 ms recovery blend after a fresh fix is accepted.
7. Stop the recording after recovery to save the field-validation log.

Do not interact with the app while driving. A second person should operate the test controls, or the demonstration should be done while stationary or with the outage simulator.

## Edge reference

The Python reference accepts external IMU frames with calibrated vehicle axes and validates them before model input. From the repository root, with the Python environment from [CONTRIBUTING.md](../CONTRIBUTING.md):

```bash
python -m unittest discover -s edge/python/tests -v
```

For a 200 Hz external stream, create the runtime with the expected input rate. It resamples the newest two seconds into the shared 10 Hz model window and declines to emit a speed estimate when timestamps or sensor continuity fail the input-integrity checks. The edge reference covers portable velocity inference only, not the complete high-rate INS, fusion, and map-matching stack. See [edge/README.md](../edge/README.md).

## Offline evaluation

```bash
python ml/scripts/fetch_iovnbd_subset.py --recording driver-a-s3c
python ml/scripts/stage12_evaluate.py
```

The evaluator loads `shared/models/velocity_cnn.onnx`, validates the manifest and hashes, and writes position, speed, drift, metrics, and trajectory artifacts. See [the benchmark index](benchmarks/README.md).

## Fixed-mount field test

The field test is separate from the offline benchmark. Mount the phone, collect an aided segment, create one 10, 30, or 60-second controlled outage, recover GNSS, save the trip log, and score it with:

```bash
python ml/scripts/evaluate_live_drive.py <trip-log.jsonl> --windows 10,30,60 --output-dir ml/reports/live_drive
```

Follow the [physical-drive validation guide](validation/real-world-validation.md) for safe collection rules, required negative-motion captures, and interpretation of the results.
