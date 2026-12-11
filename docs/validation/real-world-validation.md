# Physical-drive validation

MERIDIAN now has a deliberately small real-drive recorder in **Developer
Mode**. It does not change the navigation UI: choose a label, tap **Record**,
then tap **Stop & save** when the drive is complete. The saved JSONL file holds
10 Hz predictions, raw phone sensor values, calibration/health/confidence,
manual GNSS-aiding transitions, and a separately labelled physical GNSS
reference.

The reference GNSS remains in the file during the manual outage simulator so
that a later evaluator can score DR. It is never passed back into the live DR
engine while aiding is disabled. Phone GNSS is useful field reference, not
survey-grade ground truth; do not compare a field result directly with the
IO-VNBD benchmark without stating that difference.

## Fixed-mount blackout protocol

1. Firmly mount the phone in the vehicle. Do not hand-hold it for this test.
2. In Developer Mode, choose `Driving` and tap `Record`.
3. Drive normally with aiding enabled for at least 30–60 seconds. Wait until
   Developer Mode reports mount calibration and a nonzero confidence.
4. While continuing to drive safely, tap **Disable** on GPS/GNSS for one chosen
   duration: 10, 30, or 60 seconds. The physical GNSS stays reference-only.
5. Tap **Enable**, allow the smooth reacquisition to finish, then tap
   **Stop & save**. The saved path is displayed below the control.
6. Copy the JSONL log from the app documents `meridian_logs` directory to the
   repository computer and run:

```bash
python ml/scripts/evaluate_live_drive.py <trip-log.jsonl> --windows 10,30,60 --output-dir ml/reports/live_drive
```

The evaluator saves `live_drive_metrics.json` and
`live_drive_windows.csv`, reporting endpoint error, distance, drift percent,
update rate, confidence, and measured manual-switch latency for every available
window. A missing duration is reported as missing rather than extrapolated.

For the 10% drift gate, assess an actual 60-second blackout only when
the reported reference path has enough movement. The required comparison is:

```text
drift percent = DR endpoint error / reference distance travelled × 100
```

## Required negative-motion collection

The current IO-VNBD data cannot honestly label a parked engine, pothole,
handheld shake, or loose mount. The app lets each dedicated short capture be
labelled as `Parked / idle`, `Pothole / bump`, `Handheld shake`, or `Mount
shift`. Capture each safely and separately, across more than one phone/mount,
car, and road surface; never create a hazardous driving scenario just to get a
label.

After copying those logs, prepare—not train—the future motion-suitability data:

```bash
python ml/scripts/prepare_motion_negatives.py <drive.jsonl> <idle.jsonl> <bump.jsonl> <handheld.jsonl> <mount-shift.jsonl> --output ml/artifacts/motion_negatives.npz
```

The command fails if any of the four real negative classes is absent. It only
creates labelled windows and a manifest; it does not silently retrain the speed
model or manufacture a robustness score. A separate classifier/head must be
trained with device/vehicle/route-held-out splits before a learned
non-navigation-motion claim is made.

## What to inspect before accepting a field run

- Prediction confidence and its reason should make clear when the speed model
  is not trusted (for example during shocks, stale sensor data or an
  uncalibrated mount) instead of showing a confident speed.
- Judge GNSS fix quality from the logged `gnss.accuracy_m`, not the
  `gnss.degraded` flag, which does not track accuracy during a simulated
  blackout. The trip log does not record whether a fix was mocked or accepted;
  the acceptance rules, including rejection of mocked fixes, are in
  `mobile/lib/services/live_idr_engine.dart`.
- Disabling GNSS should switch the mode to `dead_reckoning`; re-enabling should
  return through `reacquiring` once a new fix is accepted. Use the switch
  latency reported in the JSON output.
- The trip log does not record which points were road-constrained, so do not
  describe the map line as road-snapped. The matcher's gates and its known
  limitation are in [the map-matching policy](../safety/map-matching.md).
