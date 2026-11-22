"""CED-mini backend (spec §7.5, F7, D-006). Torch is imported lazily."""

from collections.abc import Sequence

import numpy as np

from audioconvert.classify.labels import AUDIOSET_LABELS
from audioconvert.errors import ClassifierError, MissingToolError

BATCH = 16


class CedClassifier:
    """The pinned CED-mini model; outputs are already probabilities (never apply sigmoid)."""

    def __init__(self, model: str, revision: str, device: str | None = None) -> None:
        try:
            import torch
            from transformers import AutoFeatureExtractor, AutoModelForAudioClassification
        except ImportError as exc:
            raise MissingToolError(
                "torch/transformers: install the ml extra with: uv sync --all-extras"
            ) from exc
        self._torch = torch
        self.device = device or ("mps" if torch.backends.mps.is_available() else "cpu")
        self.name = f"ced-mini@{revision}"
        try:
            self._extractor = AutoFeatureExtractor.from_pretrained(
                model, revision=revision, trust_remote_code=True
            )
            self._model = (
                AutoModelForAudioClassification.from_pretrained(
                    model, revision=revision, trust_remote_code=True
                )
                .to(self.device)
                .eval()
            )
        except OSError as exc:
            raise MissingToolError(
                f"CED model {model} is not available locally ({exc}). The one-time download "
                "needs internet access; on an offline machine use --classifier heuristic."
            ) from exc
        loaded = tuple(self._model.config.id2label[i] for i in range(527))
        if loaded != AUDIOSET_LABELS:
            raise ClassifierError("CED label list differs from the vendored list")

    def score(self, windows: Sequence[np.ndarray]) -> list[dict[str, float]]:
        out: list[dict[str, float]] = []
        with self._torch.inference_mode():
            for start in range(0, len(windows), BATCH):
                batch = windows[start : start + BATCH]
                inputs = self._extractor(
                    [np.asarray(w, dtype=np.float32) for w in batch],
                    sampling_rate=16_000,
                    return_tensors="pt",
                    padding=True,
                )
                inputs = {k: v.to(self.device) for k, v in inputs.items()}
                logits = self._model(**inputs).logits.detach().cpu().numpy()
                if np.any((logits < 0) | (logits > 1)):
                    raise ClassifierError("CED output outside [0, 1]")
                for row in logits:
                    out.append(dict(zip(AUDIOSET_LABELS, (float(x) for x in row), strict=False)))
        return out
