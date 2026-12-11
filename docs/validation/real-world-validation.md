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

- Outside GNSS-aided mode, prediction confidence should fall to zero for
  shock/mount-motion cooldown, stale IMU, a missing gravity reference or
  degraded mount, and (while GNSS aiding is enabled) unarmed vehicle motion.
  In GNSS-aided mode with a fresh fix, confidence follows the fix accuracy
  instead.
- A mocked GNSS fix must be rejected. A fix worse than 100 m must not be
  accepted. A real fix with accuracy worse than 25 m but no worse than 100 m
  counts as degraded. If it passes the freshness, plausibility and recovery
  gates and is the newest accepted epoch, it shows as degraded and updates the
  aiding pose, the speed anchor only when it reports a valid measured speed
  (speed accuracy of 5 m/s or better when reported), and the heading only when
  its course is usable. It must not recalibrate the mount (only fixes of 20 m
  or better do). A late fix up to 8 s older than the last accepted epoch can
  still count as a heartbeat; it does not move the pose, speed or heading. It
  sets the status text to "validating" until the next fix (accepted or
  rejected) replaces it, and marks GNSS as degraded until the next newest
  accepted fix.
- The mode should become `dead_reckoning` without delay on disable. On enable
  it should stay in `dead_reckoning` until a fix collected after re-enabling
  is accepted, then blend through `reacquiring`; the measured latency in the
  JSON report includes that wait.
- The mobile app applies a local road constraint to DR predictions only when
  its distance and ambiguity gates pass and, at 1.5 m/s or faster, its heading
  gate; below 1.5 m/s the heading is not checked. Known limitation: when the
  previously matched road is kept even though a different road is up to 4 m
  closer, the ambiguity gate is not applied against that closer road, so the
  point can be constrained to the kept road (see [the map-matching
  policy](../safety/map-matching.md#mobile-runtime-policy)). A point that
  fails the gates gets no new correction, but dead reckoning continues from
  the last (possibly constrained) position, so the line is not an independent
  raw-DR trajectory. The trip log does not yet record which points were
  constrained, so per-point constraint status is unavailable; do not describe
  the whole line as road-snapped.
