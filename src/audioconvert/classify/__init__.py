"""Music gate entry points (spec §7)."""

from collections.abc import Sequence
from pathlib import Path

from audioconvert.classify.base import MusicClassifier
from audioconvert.classify.ced import CedClassifier
from audioconvert.classify.gate import decide, has_spoken_prior, pre_gate
from audioconvert.classify.heuristic import HeuristicClassifier
from audioconvert.classify.labels import PREDICTOR_LABELS
from audioconvert.classify.windows import Window, decode_windows, window_times
from audioconvert.config import Settings
from audioconvert.models import Classification, ProbeInfo, SourceFile, Status, WindowScore

__all__ = ["classify_files", "load_classifier"]


def load_classifier(kind: str, settings: Settings) -> MusicClassifier:
    if kind == "heuristic":
        return HeuristicClassifier()
    return CedClassifier(settings.ced_model, settings.ced_revision)


def classify_files(
    files: Sequence[SourceFile],
    settings: Settings,
    classifier: MusicClassifier | None = None,
    *,
    probes: dict[Path, ProbeInfo] | None = None,
) -> dict[Path, Classification | Status]:
    """Probe, decode windows, score in batches and decide (spec §5.1 stage A)."""
    from audioconvert import probe as audio_probe

    results: dict[Path, Classification | Status] = {}
    pending: list[tuple[SourceFile, ProbeInfo, list[Window]]] = []
    for src in files:
        if probes is not None and src.path in probes:
            info = probes[src.path]
        else:
            try:
                info = audio_probe.probe(src.path)
            except Exception:
                results[src.path] = Status.SKIPPED_NOT_AUDIO
                continue
        early = pre_gate(info, src.path, settings)
        if early is not None:
            results[src.path] = early
            continue
        times = window_times(info.duration_s)
        pending.append((src, info, decode_windows(src.path, times)))

    active = [w for _, _, wins in pending for w in wins if not w.silent]
    if active:
        if classifier is None:
            classifier = load_classifier(settings.classifier, settings)
        scores = classifier.score([w.pcm for w in active])
        backend_name = classifier.name
    else:
        scores = []
        backend_name = classifier.name if classifier is not None else settings.classifier
    cursor = 0
    for src, info, windows in pending:
        window_scores: list[WindowScore] = []
        label_sums = {label: 0.0 for label in PREDICTOR_LABELS}
        n = 0
        for w in windows:
            if w.silent:
                window_scores.append(WindowScore(w.start_s, 0.0, 0.0, True, ()))
                continue
            raw = scores[cursor]
            cursor += 1
            music = max(
                (raw.get(label, 0.0) for label in ("Music", "Musical instrument")), default=0.0
            )
            speech = max(
                (
                    raw.get(label, 0.0)
                    for label in (
                        "Speech",
                        "Narration, monologue",
                        "Conversation",
                        "Male speech, man speaking",
                        "Female speech, woman speaking",
                    )
                ),
                default=0.0,
            )
            top = tuple(sorted(raw.items(), key=lambda kv: -kv[1])[:5])
            window_scores.append(WindowScore(w.start_s, music, speech, False, top))
            for label in PREDICTOR_LABELS:
                label_sums[label] += raw.get(label, 0.0)
            n += 1
        means = {label: label_sums[label] / n for label in PREDICTOR_LABELS} if n else {}
        results[src.path] = decide(
            info,
            tuple(window_scores),
            settings,
            has_spoken_prior(info, src.path, settings),
            backend_name,
            label_means=means,
        )
    return results
