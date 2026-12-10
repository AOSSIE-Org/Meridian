"""Hash binding between the tracked portable ONNX model, normalizer and manifest."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from idr_ml.velocity_model import file_sha256, load_portable_onnx_velocity_artifact

_MODELS = Path(__file__).resolve().parents[2] / "shared" / "models"
_MODEL = "velocity_cnn.onnx"
_NORMALIZATION = "velocity_cnn.normalization.json"
_MANIFEST = "velocity_cnn.onnx.manifest.json"


class PortableArtifactHashTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        for name in (_MODEL, _NORMALIZATION, _MANIFEST):
            shutil.copyfile(_MODELS / name, self.root / name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _load(self) -> None:
        load_portable_onnx_velocity_artifact(
            self.root / _MODEL, self.root / _NORMALIZATION, self.root / _MANIFEST
        )

    def test_tracked_bundle_loads_with_either_line_ending(self) -> None:
        # Git checks JSON out with LF; a Windows export or checkout may hold CRLF.
        # Both must match the manifest, so Stage 12 runs on a fresh clone.
        path = self.root / _NORMALIZATION
        lf = path.read_bytes().replace(b"\r\n", b"\n")
        for content in (lf, lf.replace(b"\n", b"\r\n")):
            path.write_bytes(content)
            self._load()

    def test_exact_normalizer_hash_is_still_accepted(self) -> None:
        # A bundle exported with mixed line endings records the exact file hash,
        # which matches neither uniform LF nor uniform CRLF.
        path = self.root / _NORMALIZATION
        lf = path.read_bytes().replace(b"\r\n", b"\n")
        path.write_bytes(lf.replace(b"\n", b"\r\n", 1))
        manifest_path = self.root / _MANIFEST
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["artifact_sha256"]["normalization"] = file_sha256(path)
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        self._load()

    def test_normalizer_with_different_values_is_rejected(self) -> None:
        path = self.root / _NORMALIZATION
        content = path.read_bytes()
        changed = content.replace(b'"target_std": ', b'"target_std": 1', 1)
        self.assertNotEqual(content, changed)
        path.write_bytes(changed)
        with self.assertRaisesRegex(ValueError, "hash does not match"):
            self._load()

    def test_model_hash_remains_byte_exact(self) -> None:
        path = self.root / _MODEL
        path.write_bytes(path.read_bytes() + b"\0")
        with self.assertRaisesRegex(ValueError, "hash does not match"):
            self._load()


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
