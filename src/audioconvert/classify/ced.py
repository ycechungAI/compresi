"""CED-mini backend via ONNX Runtime (CoreML/CPU). No torch or transformers required."""

import hashlib
import os
import tempfile
import urllib.error
import urllib.request
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np

from audioconvert.classify.labels import AUDIOSET_LABELS
from audioconvert.errors import ClassifierError, MissingToolError

BATCH = 16
PINNED_MODEL = "mispeech/ced-mini"
PINNED_ONNX_REVISION = "41da6301d76a2b289d97aca2d91daf8f0b882dc9"
PINNED_ONNX_SHA256 = "2a86374dbe1fa03e96b0acf6a02618ac71852d12aa3d72a030b062ff1e5c5434"
_DOWNLOAD_TIMEOUT_S = 60.0


def _cache_dir() -> Path:
    override = os.environ.get("COMPRESI_CACHE_DIR")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".cache" / "compresi"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _ensure_model_file(model: str, revision: str) -> Path:
    local = Path(model).expanduser()
    if local.is_file():
        return local

    cache = _cache_dir()
    safe_model = model.replace("/", "__")
    target = cache / f"{safe_model}__{revision}__model.onnx"
    expected_sha = (
        PINNED_ONNX_SHA256 if (model == PINNED_MODEL and revision == PINNED_ONNX_REVISION) else None
    )
    if target.is_file():
        if expected_sha is None or _sha256_file(target) == expected_sha:
            return target
        target.unlink(missing_ok=True)

    url = f"https://huggingface.co/{model}/resolve/{revision}/model.onnx"
    cache.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "compresi/0.3"})
        with urllib.request.urlopen(req, timeout=_DOWNLOAD_TIMEOUT_S) as resp:
            fd, raw_tmp = tempfile.mkstemp(prefix=".ced-", suffix=".onnx.tmp", dir=cache)
            tmp_path = Path(raw_tmp)
            h = hashlib.sha256()
            with os.fdopen(fd, "wb") as out:
                while True:
                    chunk = resp.read(1 << 18)
                    if not chunk:
                        break
                    out.write(chunk)
                    h.update(chunk)
        digest = h.hexdigest()
        if expected_sha is not None and digest != expected_sha:
            tmp_path.unlink(missing_ok=True)
            raise ClassifierError(
                f"CED ONNX checksum mismatch: got {digest}, expected {expected_sha}"
            )
        os.replace(tmp_path, target)
        return target
    except (OSError, urllib.error.URLError) as exc:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
        raise MissingToolError(
            f"CED ONNX model {model}@{revision} is not available locally ({exc}). "
            "The one-time 10.9 MB download needs internet access; on an offline machine "
            "use --classifier heuristic."
        ) from exc


def _create_session(ort: Any, model_path: Path, device: str | None) -> tuple[Any, str]:
    available = set(ort.get_available_providers())
    if device in (None, "coreml") and "CoreMLExecutionProvider" in available:
        providers = ["CoreMLExecutionProvider", "CPUExecutionProvider"]
    else:
        providers = ["CPUExecutionProvider"]

    sess_opts = ort.SessionOptions()
    try:
        session = ort.InferenceSession(str(model_path), sess_options=sess_opts, providers=providers)
    except Exception:
        if providers == ["CPUExecutionProvider"]:
            raise
        session = ort.InferenceSession(
            str(model_path), sess_options=sess_opts, providers=["CPUExecutionProvider"]
        )
    active = session.get_providers()
    active_dev = "coreml" if active and active[0] == "CoreMLExecutionProvider" else "cpu"
    return session, active_dev


class CedClassifier:
    """Pinned CED-mini ONNX model; takes 16 kHz mono float32 PCM and outputs probabilities."""

    def __init__(self, model: str, revision: str, device: str | None = None) -> None:
        try:
            import onnxruntime as ort
        except ImportError as exc:
            raise MissingToolError(
                "onnxruntime: install the ml extra with: uv sync --extra ml"
            ) from exc
        model_path = _ensure_model_file(model, revision)
        self._session, self.device = _create_session(ort, model_path, device)
        self._input_name: str = self._session.get_inputs()[0].name
        self._output_name: str = self._session.get_outputs()[0].name
        self.name = f"ced-mini@{revision}"

    def score(self, windows: Sequence[np.ndarray]) -> list[dict[str, float]]:
        out: list[dict[str, float]] = []
        for start in range(0, len(windows), BATCH):
            batch = [
                np.asarray(w, dtype=np.float32).reshape(-1) for w in windows[start : start + BATCH]
            ]
            max_len = max((len(w) for w in batch), default=0)
            if max_len == 0:
                continue
            arr = np.zeros((len(batch), max_len), dtype=np.float32)
            for i, w in enumerate(batch):
                arr[i, : len(w)] = w
            probs = np.asarray(
                self._session.run([self._output_name], {self._input_name: arr})[0],
                dtype=np.float32,
            )
            if probs.ndim == 1:
                probs = probs.reshape(1, -1)
            if probs.shape[-1] != len(AUDIOSET_LABELS):
                got, want = probs.shape[-1], len(AUDIOSET_LABELS)
                raise ClassifierError(f"CED ONNX output has {got} classes, expected {want}")
            if np.any((probs < 0) | (probs > 1)):
                raise ClassifierError("CED output outside [0, 1]")
            for row in probs:
                out.append(dict(zip(AUDIOSET_LABELS, (float(x) for x in row), strict=False)))
        return out
