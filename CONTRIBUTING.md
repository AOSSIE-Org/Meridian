# Contributing to MERIDIAN

Thank you for considering a contribution to MERIDIAN. We welcome contributions from everyone. By taking part in this project you agree to follow the [AOSSIE Code of Conduct](https://github.com/AOSSIE-Org/Info/blob/main/CODE_OF_CONDUCT.md) and the [AOSSIE contribution rules](https://github.com/AOSSIE-Org/Info/blob/main/Rules/Contribution.md).

## Discord communication is mandatory

All project communication happens on Discord; GitHub notifications are not monitored.

- Join the [AOSSIE Discord server](https://discord.gg/hjUhu33uAn) before starting any work, and link your GitHub account through the Gitcord bot as described there.
- Post your issue and PR updates in the MERIDIAN channel. **PRs without a Discord update will not be reviewed or may be delayed.**

## Table of contents

- [How can I contribute?](#how-can-i-contribute)
- [Coding with AI](#coding-with-ai)
- [Getting started](#getting-started)
- [Development workflow](#development-workflow)
- [Project rules](#project-rules)
- [Pull request guidelines](#pull-request-guidelines)
- [Code style](#code-style)

## How can I contribute?

### Submit issues

- Use the [issue tracker](https://github.com/AOSSIE-Org/Meridian/issues) for bug reports and feature requests.
- Search existing issues first and do not submit duplicates.

### Contribute code

For changes that need a significant amount of code:

1. **Submit an issue** describing the bug or feature.
2. **Get assigned.** Preferably wait to be assigned before starting. If an issue has no assignee and no active PR for 2+ days, say under the issue that you are working on it, then start.
3. **Submit your PR** addressing the issue.

Small changes (typos, a broken link) can go straight to a PR. Pull requests unrelated to an issue may be closed or take longer to review. Focus on one issue at a time and do not open duplicate PRs; help review the existing one instead.

## Coding with AI

AI-assisted contributions are accepted under the [AOSSIE AI usage policy](https://github.com/AOSSIE-Org/Info/blob/main/Rules/AI.md). Disclose AI use in the PR description's AI usage section, say which parts it touched, and make sure you understand and have verified everything you submit.

## Getting started

### Prerequisites

| Area | Requirement |
| --- | --- |
| Python ML pipeline and edge reference | Python 3.11–3.14 (CI uses 3.13); see the PyTorch note below |
| Mobile app | Flutter 3.47.2 (the version CI uses), Android SDK, an Android device or emulator |
| Git | A fork of this repository |

### Setup

```bash
# Fork AOSSIE-Org/Meridian on GitHub, then:
git clone https://github.com/<your-username>/Meridian.git
cd Meridian
git remote add upstream https://github.com/AOSSIE-Org/Meridian.git
```

The pinned PyTorch (2.9.1, needed only by `ml/tests/test_velocity_model.py` and training) has wheels for Python 3.10–3.14 on Linux (x86_64, aarch64), Windows x64 and Apple Silicon macOS; there are none for Intel Macs or Python 3.15+. On those, run the Python checks in a Linux container or VM; contract validation, the edge tests and the other ML tests do not need PyTorch.

Python (from the repository root; this mirrors CI):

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
```

Flutter:

```bash
cd mobile
flutter pub get
cd ..
```

Training and export stages need the extra packages in `ml/requirements.txt` and, for TFLite export, TensorFlow; see [`ml/README.md`](ml/README.md). Raw datasets are downloaded locally and are never committed.

## Development workflow

### 1. Create a branch from the latest `master`

```bash
git fetch upstream
git switch -c fix/short-description upstream/master
```

Use a prefix that matches the change: `feat/`, `fix/`, `docs/`, `test/`, `refactor/`, `chore/`.

### 2. Make your changes

Keep the change focused on one issue. Update documentation when behaviour or setup changes.

### 3. Run the same checks as CI

CI ([`.github/workflows/verify.yml`](.github/workflows/verify.yml)) runs these on every PR. Run the ones your change touches, and all of them if you are unsure:

```bash
# Shared contract, ML and edge (repository root)
python -m idr_ml.validate_contract
python -m unittest discover -s ml/tests -v
python -m unittest discover -s edge/python/tests -v

# Mobile
cd mobile
flutter analyze
flutter test
flutter build apk --debug   # when Android, Gradle or native files change
```

Add tests for new behaviour: Python `unittest` cases in `ml/tests/` or `edge/python/tests/` (synthetic arrays, no network, no raw datasets), and Dart tests in `mobile/test/`.

### 4. Commit

Use conventional commit messages with a scope: `feat(mobile): ...`, `fix(ml): ...`, `docs: ...`. Scopes are `mobile`, `ml`, `edge`, `shared`, `docs`, and `ci`.

### 5. Keep your branch up to date and push

```bash
git fetch upstream
git rebase upstream/master
git push origin fix/short-description
```

## Project rules

These keep the mobile app, the ML pipeline and the edge runtime consistent and the navigation output safe.

- **Shared contract first.** Feature order, tensor shapes, normalization, telemetry fields and model manifests live in [`shared/`](shared/README.md). A change there needs a `contract_version` bump and matching updates in `ml`, `edge` and `mobile` in the same PR. Model binaries and manifests are hash-bound: re-export them with `ml/scripts/stage10_export.py` instead of editing them by hand.
- **Navigation safety.** Map matching fails closed and raw GNSS is never snapped to a road. The thresholds in [`docs/safety/map-matching.md`](docs/safety/map-matching.md) are a safety policy: discuss any change in an issue first and update that document with it. Changes to GNSS acceptance, dead reckoning, the speed filter or mode switching need tests that cover the failure case, not only the happy path.
- **Honest claims.** Documentation separates offline replay results from unmeasured road performance. Do not present pending work (a live EKF/UKF, physical latency or drift measurements, a compiled C++ edge engine) as done, and update [`docs/capability-status.md`](docs/capability-status.md) when a capability changes state.
- **Data and licences.** Never commit IO-VNBD, STRIDE or other raw data, or secrets such as keystores and `.env` files. Keep the OpenStreetMap attribution visible in the app, and update [`docs/third-party-notices.md`](docs/third-party-notices.md) when you add a dataset or dependency.
- **Location privacy.** Trip logs and screenshots contain location data. Do not commit them unless they have been reviewed and are free of personal or sensitive places.

## Pull request guidelines

### Before submitting

- [ ] The change addresses one issue and follows the project style
- [ ] The relevant checks above pass locally
- [ ] Tests are added or updated for new behaviour
- [ ] Documentation is updated
- [ ] Your branch is rebased on the latest `upstream/master`
- [ ] The PR is easy to review from the reviewer's perspective

### Submitting

Open the PR against `AOSSIE-Org/Meridian:master` and fill in the PR template completely: description, linked issue (`Closes #N`), screenshots for UI changes, testing steps, checklist, and the AI usage disclosure. PRs without a template-compliant description may be closed without review.

### After submitting

- Post your PR in the MERIDIAN Discord channel (**mandatory**).
- Address every automated review comment (for example CodeRabbit) with a fix or a reply explaining why not.
- Respond to review comments promptly and push changes as new commits.
- Use `[WIP]` in the title for incomplete PRs, but do not use it to hold an issue.

## Code style

- **General:** meaningful names, small focused functions, comments that explain *why*, no dead code or debug output, no unnecessary complexity.
- **Dart:** follow `flutter_lints` (see [`mobile/analysis_options.yaml`](mobile/analysis_options.yaml)); `flutter analyze` must report no issues.
- **Python:** PEP 8, type hints and docstrings as in `ml/src/idr_ml`, standard-library `unittest` for tests.
