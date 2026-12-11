# ML and replay pipeline

`idr_ml` owns IO-VNBD/STRIDE ingestion, timestamp synchronization, mount calibration, velocity training, offline replay, model export, and reproducible evaluation. Shared input/output contracts live in [`../shared`](../shared).

## Environment

From the repository root, use Python 3.11–3.13 on a platform listed in [CONTRIBUTING.md](../CONTRIBUTING.md). Set up the
environment from [CONTRIBUTING.md](../CONTRIBUTING.md), then add the training
and export packages:

```bash
python -m pip install -r ml/requirements.txt
python -m idr_ml.validate_contract
```

Raw datasets, checkpoints, reports, and local package caches are intentionally ignored by Git.

## Current runtime-equivalent model

The data layout and the exact Stage 5 and Stage 10 commands are in the
[Reproduce section of the v2 training record](../docs/model-training-v2.md#reproduce).
No script downloads the full training set yet.

The Stage 5 model is a bounded velocity prior, not a standalone absolute-speed
replacement. At runtime its changes are fused into the GNSS-anchored inertial
state. The stage records a raw-prior baseline comparison but does not allow a
raw model value to reset navigation speed.

Stage 10 also needs TensorFlow for the TFLite export (ONNX is already in `ml/requirements.txt`):

```bash
python -m pip install tensorflow
```

## Deployable-model held-out position replay

The tracked Stage 12 deliverable evaluates the current runtime-equivalent model
on IO-VNBD Driver A S3c. Download the public source pair, then run:

```bash
python ml/scripts/fetch_iovnbd_subset.py --recording driver-a-s3c
python ml/scripts/stage12_evaluate.py
```

It writes position, speed-tracking, and drift-versus-distance SVGs together
with CSV/JSON metrics under
[`../docs/benchmarks/iovnbd-driver-a-s3c-stage12/`](../docs/benchmarks/iovnbd-driver-a-s3c-stage12/).
The held-out replay passes the 10% offline drift gate at 5.08%; a
fixed-mount field drive is still required for road validation.

## Field-drive evaluation

After recording a fixed-mount drive in Developer Mode, score the copied JSONL file with:

```bash
python ml/scripts/evaluate_live_drive.py <trip-log.jsonl> --windows 10,30,60 --output-dir ml/reports/live_drive
```

See [`../docs/validation/real-world-validation.md`](../docs/validation/real-world-validation.md) for the collection protocol and known validation boundary.
