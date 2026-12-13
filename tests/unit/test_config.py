"""Spec §8.8 and §16: defaults, effort profiles and settings_hash."""

import dataclasses
import os
import re
import sys
from typing import Any

import pytest

from audioconvert import config, proc
from audioconvert.config import EFFORT_PROFILES, EffortProfile, Settings, settings_hash

pytestmark = pytest.mark.unit


def test_settings_defaults_match_spec_16() -> None:
    s = Settings()
    expected: dict[str, Any] = {
        "recursive": False,
        "follow_symlinks": False,
        "probe_all": False,
        "include_video": False,
        "classifier": "ced",
        "ced_model": "mispeech/ced-mini",
        "ced_revision": "41da6301d76a2b289d97aca2d91daf8f0b882dc9",
        "min_duration_s": 15.0,
        "tau_music": 0.50,
        "tau_music_low": 0.30,
        "tau_speech": 0.50,
        "music_ratio_hi": 0.60,
        "music_ratio_lo": 0.30,
        "speech_ratio_max": 0.30,
        "uncertain_policy": "skip",
        "force_music": False,
        "effort": "normal",
        "eps_mean": 0.02,
        "eps_min": 0.08,
        "hf_lsd_tol_db": 2.0,  # D-010 (was 1.0)
        "stereo_tol_db": 0.5,
        "prior_v": 5.0,
        "v_min": 0.0,
        "v_max": 9.0,
        "lowpass_hz": None,
        "dual_mono_side_db": -50.0,
        "compat": "standard",
        "mp3_reencode_above_kbps": 160,
        "art": "shrink",
        "art_max_px": 300,
        "art_max_bytes": 48_000,
        "tags": "essential",
        "use_repack": True,
        # v0.2 image pipeline (§16, D-015)
        "media": "audio",
        "image_target_bytes": 1_000_000,
        "image_format": "jpeg",
        "image_width": None,
        "image_height": None,
        "image_min_side": 1024,
        "image_quality_min": 45,
        "image_quality_step": 10,
        "image_ssim_floor": 0.98,
        "image_ssim_p10_floor": 0.95,
        "image_psnr_min_db": 35.0,
        "pdf_quality": None,
        "pdf_max_dpi": None,
        "pdf_max_px": None,
        "video_resolution": "psp",
        "video_scale_mode": "pad",
        "video_profile": "auto",
        "video_crf": None,
        "video_preset": None,
        "video_audio_bitrate": "128k",
        "video_max_part_minutes": None,
        "video_burn_subtitles": True,
        "video_threads": None,
        "force": False,
        "overwrite": False,
        "dry_run": False,
    }
    actual = {f.name: getattr(s, f.name) for f in dataclasses.fields(Settings) if f.name != "jobs"}
    assert actual == expected


def test_jobs_default_leaves_one_core_free() -> None:
    assert Settings().jobs == max(1, (os.cpu_count() or 2) - 1)
    assert Settings().jobs >= 1


def test_settings_are_frozen_and_slotted() -> None:
    s = Settings()
    with pytest.raises(dataclasses.FrozenInstanceError):
        s.eps_min = 0.1  # type: ignore[misc]
    assert not hasattr(s, "__dict__")


# --- effort profiles (spec §8.8) ---


def test_effort_profile_names() -> None:
    assert set(EFFORT_PROFILES) == {"fast", "normal", "max"}


def test_every_settings_effort_value_has_a_profile() -> None:
    assert Settings().effort in EFFORT_PROFILES


def test_profiles_have_no_algo_quality() -> None:
    # D-002: one LAME_Q for every encode, so no profile carries a -q.
    assert "algo_quality" not in {f.name for f in dataclasses.fields(EffortProfile)}


def test_fast_profile() -> None:
    p = EFFORT_PROFILES["fast"]
    assert (p.n_excerpts, p.excerpt_s, p.step, p.max_evals) == (2, 8.0, 0.75, 3)
    assert p.downward_only is True
    assert p.tol is None
    assert (p.per_channel_visqol, p.holdout) == (False, False)
    assert p.predictor_margin_v == -0.5


def test_normal_profile() -> None:
    p = EFFORT_PROFILES["normal"]
    assert (p.n_excerpts, p.excerpt_s, p.step, p.tol, p.max_evals) == (3, 10.0, 1.0, 0.25, 8)
    assert p.downward_only is False
    assert (p.per_channel_visqol, p.holdout) == (False, False)
    assert p.predictor_margin_v == 0.0


def test_max_profile() -> None:
    p = EFFORT_PROFILES["max"]
    assert (p.n_excerpts, p.excerpt_s, p.step, p.tol, p.max_evals) == (6, 12.0, 1.0, 0.10, 14)
    assert p.downward_only is False
    assert (p.per_channel_visqol, p.holdout) == (True, True)
    assert p.predictor_margin_v == 0.0


def test_profiles_are_frozen() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        EFFORT_PROFILES["normal"].max_evals = 99  # type: ignore[misc]


# --- settings_hash (spec §16) ---

# Every Settings field is either hashed or listed here, so adding a field forces a decision.
UNHASHED = {
    "recursive",
    "follow_symlinks",
    "probe_all",
    "prior_v",
    "v_min",
    "v_max",
    "use_repack",
    "video_threads",
    "jobs",
    "force",
    "overwrite",
    "dry_run",
}

# One changed value per hashed field.
CHANGED: dict[str, Any] = {
    "effort": "max",
    "eps_mean": 0.03,
    "eps_min": 0.09,
    "hf_lsd_tol_db": 1.5,
    "stereo_tol_db": 0.75,
    "lowpass_hz": 17000,
    "compat": "strict",
    "art": "drop",
    "art_max_px": 200,
    "art_max_bytes": 24_000,
    "tags": "all",
    "mp3_reencode_above_kbps": 192,
    "dual_mono_side_db": -45.0,
    "include_video": True,
    "classifier": "heuristic",
    "ced_model": "mispeech/ced-tiny",
    "ced_revision": "0" * 40,
    "min_duration_s": 20.0,
    "tau_music": 0.55,
    "tau_music_low": 0.35,
    "tau_speech": 0.45,
    "music_ratio_hi": 0.65,
    "music_ratio_lo": 0.25,
    "speech_ratio_max": 0.35,
    "uncertain_policy": "convert",
    "force_music": True,
    "media": "images",
    "image_target_bytes": 900_000,
    "image_format": "webp",
    "image_width": 800,
    "image_height": 600,
    "image_min_side": 512,
    "image_quality_min": 40,
    "image_quality_step": 5,
    "image_ssim_floor": 0.99,
    "image_ssim_p10_floor": 0.96,
    "image_psnr_min_db": 40.0,
    "pdf_quality": 0.5,
    "pdf_max_dpi": 120,
    "pdf_max_px": 1200,
    "video_resolution": "720pw",
    "video_scale_mode": "crop",
    "video_profile": "baseline",
    "video_crf": 20,
    "video_preset": "fast",
    "video_audio_bitrate": "160k",
    "video_max_part_minutes": 60.0,
    "video_burn_subtitles": False,
}

# Fields that must not change the hash, with a changed value for each.
CHANGED_UNHASHED: dict[str, Any] = {
    "recursive": True,
    "follow_symlinks": True,
    "probe_all": True,
    "prior_v": 6.0,
    "v_min": 1.0,
    "v_max": 8.0,
    "use_repack": False,
    "video_threads": 4,
    "jobs": 99,
    "force": True,
    "overwrite": True,
    "dry_run": True,
}


def test_hash_is_a_sha256_hex_digest() -> None:
    assert re.fullmatch(r"[0-9a-f]{64}", settings_hash(Settings()))


def test_hash_is_equal_for_equal_settings() -> None:
    assert settings_hash(Settings()) == settings_hash(Settings())
    assert settings_hash(Settings(eps_min=0.1)) == settings_hash(Settings(eps_min=0.1))


def test_hash_changes_when_eps_min_changes() -> None:
    assert settings_hash(Settings()) != settings_hash(Settings(eps_min=0.09))


def test_hash_ignores_jobs() -> None:
    assert settings_hash(Settings(jobs=1)) == settings_hash(Settings(jobs=64))


def test_every_settings_field_is_classified() -> None:
    names = {f.name for f in dataclasses.fields(Settings)}
    assert names == set(config.HASHED_FIELDS) | UNHASHED
    assert set(config.HASHED_FIELDS).isdisjoint(UNHASHED)
    assert set(CHANGED) == set(config.HASHED_FIELDS)
    assert set(CHANGED_UNHASHED) == UNHASHED


@pytest.mark.parametrize("name", sorted(CHANGED))
def test_hash_changes_with_each_hashed_field(name: str) -> None:
    changed = dataclasses.replace(Settings(), **{name: CHANGED[name]})
    assert getattr(changed, name) != getattr(Settings(), name)
    assert settings_hash(changed) != settings_hash(Settings())


@pytest.mark.parametrize("name", sorted(CHANGED_UNHASHED))
def test_hash_ignores_each_unhashed_field(name: str) -> None:
    changed = dataclasses.replace(Settings(), **{name: CHANGED_UNHASHED[name]})
    assert getattr(changed, name) != getattr(Settings(), name)
    assert settings_hash(changed) == settings_hash(Settings())


def test_canonical_json_is_sorted_and_compact() -> None:
    text = config._canonical_json(Settings())
    assert " " not in text
    assert text.startswith('{"art":"shrink",')
    keys = re.findall(r'"([a-z0-9_]+)":', text)
    assert keys == sorted(keys)


def test_hash_is_stable_across_processes() -> None:
    # Python salts str hashes per process; the digest must not depend on that.
    code = (
        "from audioconvert.config import Settings, settings_hash; print(settings_hash(Settings()))"
    )
    digests = {
        proc.run([sys.executable, "-c", code], timeout_s=60).stdout.decode().strip()
        for _ in range(2)
    }
    assert digests == {settings_hash(Settings())}
