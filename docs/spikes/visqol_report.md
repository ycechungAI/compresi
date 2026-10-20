# T0.4 ViSQOL spike raw tables (2026-10-19)

```
LAME 64bits version 4.0 (https://lame.sourceforge.io)
ffmpeg version 9.0.2 Copyright (c) 2000-2026 the FFmpeg developers
mpg123 1.33.7
3.13.16
2.5.4
```

## F6 timing: `measure_from_arrays`, 10 s 48 kHz mono excerpt

| config | numba active | create() s | first call s | warm median s | calls |
|---|---|---|---|---|---|
| accel, warm numba cache, all threads | True | 0.022 | 0.898 | 0.381 | 6 |
| accel, cold numba cache (fresh NUMBA_CACHE_DIR) | True | 0.017 | 6.066 | 0.359 | 3 |
| accel, NUMBA_NUM_THREADS=1 (worker setting) | True | 0.017 | 2.105 | 1.616 | 4 |
| no accel (numba import blocked = extra not installed) | False | 0.016 | 12.214 | 12.232 | 2 |

Scores per config (repr):

- accel, warm numba cache, all threads: 3.4898269572036416, 3.4898269572036416, 3.4898269572036273, 3.489826957203631, 3.48982695720364, 3.489826957203624
- accel, cold numba cache (fresh NUMBA_CACHE_DIR): 3.4898269572036327, 3.489826957203622, 3.489826957203641
- accel, NUMBA_NUM_THREADS=1 (worker setting): 3.489826957203629, 3.4898269572036433, 3.4898269572036327, 3.489826957203637
- no accel (numba import blocked = extra not installed): 3.4898269572036273, 3.4898269572036362

## Determinism and sanity

```
{
 "same_pair_5_calls": [
  3.4203472183289367,
  3.420347218328926,
  3.4203472183289687,
  3.420347218328956,
  3.420347218328944
 ],
 "max_abs_spread": 4.263256414560601e-14,
 "identical_pair": 4.7321012530423285,
 "white_noise_added": {
  "-40": 4.705425060614962,
  "-30": 4.537039770854698,
  "-20": 4.003522937165705
 },
 "duration_mismatch_8s_vs_10s": 4.577790445223327
}
```

## Lowpass pinning check (stderr transition band)

| signal | argument | transition band Hz |
|---|---|---|
| music_stereo | reference (-b 128) | (16538, 17071) |
| music_stereo | -V 5 --lowpass 16.538 | (16538, 17071) |
| music_stereo | -V 5 --lowpass 17.000 | (16538, 17071) |
| music_stereo | -V 5 --lowpass 17.071 | (17249, 17782) |
| music_stereo | -V 5 --lowpass 17.500 | (17249, 17782) |
| music_stereo | -V 5 --lowpass 18.000 | (17960, 18494) |
| music_mono | reference (-b 128) | (20094, 20627) |
| music_mono | -V 5 --lowpass 20.000 | (20094, 20627) |
| music_mono | -V 5 --lowpass 20.500 | (20094, 20627) |
| music_mono | -V 5 --lowpass 20.627 | (20094, 20627) |
| music_mono | -V 5 --lowpass 21.000 | (20805, 21339) |

## Quality vs CBR 128 (3 x 9 s cores); (reference band, LAME-tag lowpass) per signal: {'music_stereo': ((16538, 17071), 17000), 'music_dualmono': ((16538, 17071), 17000), 'music_mono': ((20094, 20627), 20500), 'transient_stereo': ((16538, 17071), 17000)}

| signal | setting | lowpass arg kHz (pin) | -q | q mean | dq mean | dq min | bytes vs CBR128 % | stderr band |
|---|---|---|---|---|---|---|---|---|
| music_stereo | CBR 128 (reference) | - | - | 3.447 | 0.000 | 0.000 | 0.000 | (16538, 17071) |
| music_stereo | V4 | 17.071 (A: upper edge) | 0 | 3.932 | 0.484 | 0.437 | 43.516 | (17249, 17782) |
| music_stereo | V5 | 17.071 (A: upper edge) | 0 | 3.837 | 0.390 | 0.339 | 26.281 | (17249, 17782) |
| music_stereo | V6 | 17.071 (A: upper edge) | 0 | 3.755 | 0.307 | 0.227 | 12.838 | (17249, 17782) |
| music_stereo | V7 | 17.071 (A: upper edge) | 0 | 3.653 | 0.205 | 0.107 | 1.195 | (17249, 17782) |
| music_stereo | V8 | 17.071 (A: upper edge) | 0 | 3.609 | 0.161 | 0.077 | -2.764 | (17249, 17782) |
| music_stereo | V0 | 17.0 (B: tag value) | 0 | 3.855 | 0.408 | 0.388 | 108.424 | (16538, 17071) |
| music_stereo | V1 | 17.0 (B: tag value) | 0 | 3.854 | 0.406 | 0.388 | 87.962 | (16538, 17071) |
| music_stereo | V2 | 17.0 (B: tag value) | 0 | 3.835 | 0.388 | 0.365 | 66.109 | (16538, 17071) |
| music_stereo | V3 | 17.0 (B: tag value) | 0 | 3.813 | 0.366 | 0.338 | 56.298 | (16538, 17071) |
| music_stereo | V4 | 17.0 (B: tag value) | 0 | 3.761 | 0.313 | 0.270 | 41.248 | (16538, 17071) |
| music_stereo | V5 | 17.0 (B: tag value) | 0 | 3.686 | 0.238 | 0.201 | 24.644 | (16538, 17071) |
| music_stereo | V6 | 17.0 (B: tag value) | 0 | 3.627 | 0.179 | 0.115 | 11.566 | (16538, 17071) |
| music_stereo | V7 | 17.0 (B: tag value) | 0 | 3.535 | 0.088 | 0.012 | 0.230 | (16538, 17071) |
| music_stereo | V8 | 17.0 (B: tag value) | 0 | 3.497 | 0.049 | -0.018 | -3.591 | (16538, 17071) |
| music_stereo | V5 | 17.0 (B: tag value) | 2 | 3.686 | 0.238 | 0.201 | 24.644 | (16538, 17071) |
| music_stereo | V5 | 17.0 (B: tag value) | 5 | 3.686 | 0.238 | 0.201 | 25.562 | (16538, 17071) |
| music_dualmono | CBR 128 (reference) | - | - | 3.843 | 0.000 | 0.000 | 0.000 | (16538, 17071) |
| music_dualmono | V4 | 17.071 (A: upper edge) | 0 | 3.966 | 0.123 | 0.107 | -20.361 | (17249, 17782) |
| music_dualmono | V5 | 17.071 (A: upper edge) | 0 | 3.853 | 0.010 | -0.021 | -31.162 | (17249, 17782) |
| music_dualmono | V6 | 17.071 (A: upper edge) | 0 | 3.766 | -0.077 | -0.127 | -38.036 | (17249, 17782) |
| music_dualmono | V7 | 17.071 (A: upper edge) | 0 | 3.660 | -0.182 | -0.251 | -43.317 | (17249, 17782) |
| music_dualmono | V8 | 17.071 (A: upper edge) | 0 | 3.639 | -0.204 | -0.277 | -44.960 | (17249, 17782) |
| music_dualmono | V0 | 17.0 (B: tag value) | 0 | 3.857 | 0.014 | 0.011 | 25.668 | (16538, 17071) |
| music_dualmono | V1 | 17.0 (B: tag value) | 0 | 3.854 | 0.011 | 0.007 | 11.937 | (16538, 17071) |
| music_dualmono | V2 | 17.0 (B: tag value) | 0 | 3.843 | 0.000 | -0.003 | -2.804 | (16538, 17071) |
| music_dualmono | V3 | 17.0 (B: tag value) | 0 | 3.825 | -0.018 | -0.024 | -11.204 | (16538, 17071) |
| music_dualmono | V4 | 17.0 (B: tag value) | 0 | 3.789 | -0.054 | -0.070 | -21.668 | (16538, 17071) |
| music_dualmono | V5 | 17.0 (B: tag value) | 0 | 3.699 | -0.143 | -0.160 | -32.013 | (16538, 17071) |
| music_dualmono | V6 | 17.0 (B: tag value) | 0 | 3.633 | -0.210 | -0.240 | -38.684 | (16538, 17071) |
| music_dualmono | V7 | 17.0 (B: tag value) | 0 | 3.541 | -0.302 | -0.353 | -43.811 | (16538, 17071) |
| music_dualmono | V8 | 17.0 (B: tag value) | 0 | 3.521 | -0.322 | -0.376 | -45.406 | (16538, 17071) |
| music_dualmono | V5 | 17.0 (B: tag value) | 2 | 3.699 | -0.143 | -0.160 | -32.013 | (16538, 17071) |
| music_dualmono | V5 | 17.0 (B: tag value) | 5 | 3.699 | -0.143 | -0.160 | -31.476 | (16538, 17071) |
| music_dualmono | V0 mono cand | 17.0 (B: tag value) | 0 | 3.855 | 0.013 | 0.009 | 5.623 | (16538, 17071) |
| music_dualmono | V1 mono cand | 17.0 (B: tag value) | 0 | 3.844 | 0.001 | -0.002 | -4.944 | (16538, 17071) |
| music_dualmono | V2 mono cand | 17.0 (B: tag value) | 0 | 3.822 | -0.021 | -0.027 | -16.286 | (16538, 17071) |
| music_dualmono | V3 mono cand | 17.0 (B: tag value) | 0 | 3.805 | -0.038 | -0.048 | -21.167 | (16538, 17071) |
| music_dualmono | V4 mono cand | 17.0 (B: tag value) | 0 | 3.768 | -0.074 | -0.089 | -28.351 | (16538, 17071) |
| music_dualmono | V5 mono cand | 17.0 (B: tag value) | 0 | 3.694 | -0.149 | -0.176 | -36.442 | (16538, 17071) |
| music_dualmono | V6 mono cand | 17.0 (B: tag value) | 0 | 3.633 | -0.210 | -0.241 | -43.001 | (16538, 17071) |
| music_dualmono | V7 mono cand | 17.0 (B: tag value) | 0 | 3.534 | -0.309 | -0.358 | -48.225 | (16538, 17071) |
| music_dualmono | V8 mono cand | 17.0 (B: tag value) | 0 | 3.489 | -0.354 | -0.384 | -50.895 | (16538, 17071) |
| music_mono | CBR 128 (reference) | - | - | 4.644 | 0.000 | 0.000 | 0.000 | (20094, 20627) |
| music_mono | V4 | 20.627 (A: upper edge) | 0 | 4.465 | -0.179 | -0.221 | -22.707 | (20094, 20627) |
| music_mono | V5 | 20.627 (A: upper edge) | 0 | 4.269 | -0.375 | -0.429 | -32.379 | (20094, 20627) |
| music_mono | V6 | 20.627 (A: upper edge) | 0 | 4.126 | -0.519 | -0.579 | -39.907 | (20094, 20627) |
| music_mono | V7 | 20.627 (A: upper edge) | 0 | 3.980 | -0.665 | -0.753 | -45.873 | (20094, 20627) |
| music_mono | V8 | 20.627 (A: upper edge) | 0 | 3.882 | -0.762 | -0.822 | -49.029 | (20094, 20627) |
| music_mono | V0 | 20.5 (B: tag value) | 0 | 4.660 | 0.016 | 0.013 | 17.817 | (20094, 20627) |
| music_mono | V1 | 20.5 (B: tag value) | 0 | 4.646 | 0.002 | -0.002 | 5.296 | (20094, 20627) |
| music_mono | V2 | 20.5 (B: tag value) | 0 | 4.602 | -0.043 | -0.055 | -8.215 | (20094, 20627) |
| music_mono | V3 | 20.5 (B: tag value) | 0 | 4.566 | -0.078 | -0.096 | -14.037 | (20094, 20627) |
| music_mono | V4 | 20.5 (B: tag value) | 0 | 4.465 | -0.179 | -0.221 | -22.707 | (20094, 20627) |
| music_mono | V5 | 20.5 (B: tag value) | 0 | 4.269 | -0.375 | -0.429 | -32.379 | (20094, 20627) |
| music_mono | V6 | 20.5 (B: tag value) | 0 | 4.126 | -0.519 | -0.579 | -39.907 | (20094, 20627) |
| music_mono | V7 | 20.5 (B: tag value) | 0 | 3.980 | -0.665 | -0.753 | -45.873 | (20094, 20627) |
| music_mono | V8 | 20.5 (B: tag value) | 0 | 3.882 | -0.762 | -0.822 | -49.029 | (20094, 20627) |
| music_mono | V5 | 20.5 (B: tag value) | 2 | 4.269 | -0.375 | -0.429 | -32.379 | (20094, 20627) |
| music_mono | V5 | 20.5 (B: tag value) | 5 | 4.269 | -0.375 | -0.429 | -31.848 | (20094, 20627) |
| transient_stereo | CBR 128 (reference) | - | - | 4.496 | 0.000 | 0.000 | 0.000 | (16538, 17071) |
| transient_stereo | V4 | 17.071 (A: upper edge) | 0 | 4.600 | 0.104 | 0.088 | -10.020 | (17249, 17782) |
| transient_stereo | V5 | 17.071 (A: upper edge) | 0 | 4.568 | 0.072 | 0.050 | -22.445 | (17249, 17782) |
| transient_stereo | V6 | 17.071 (A: upper edge) | 0 | 4.552 | 0.056 | 0.023 | -32.095 | (17249, 17782) |
| transient_stereo | V7 | 17.071 (A: upper edge) | 0 | 4.514 | 0.018 | -0.001 | -40.053 | (17249, 17782) |
| transient_stereo | V8 | 17.071 (A: upper edge) | 0 | 4.487 | -0.009 | -0.035 | -43.390 | (17249, 17782) |
| transient_stereo | V0 | 17.0 (B: tag value) | 0 | 4.585 | 0.089 | 0.078 | 44.511 | (16538, 17071) |
| transient_stereo | V1 | 17.0 (B: tag value) | 0 | 4.581 | 0.085 | 0.072 | 21.876 | (16538, 17071) |
| transient_stereo | V2 | 17.0 (B: tag value) | 0 | 4.570 | 0.074 | 0.066 | 7.555 | (16538, 17071) |
| transient_stereo | V3 | 17.0 (B: tag value) | 0 | 4.568 | 0.071 | 0.063 | -0.909 | (16538, 17071) |
| transient_stereo | V4 | 17.0 (B: tag value) | 0 | 4.555 | 0.058 | 0.046 | -10.277 | (16538, 17071) |
| transient_stereo | V5 | 17.0 (B: tag value) | 0 | 4.524 | 0.028 | 0.010 | -22.741 | (16538, 17071) |
| transient_stereo | V6 | 17.0 (B: tag value) | 0 | 4.511 | 0.015 | -0.012 | -32.326 | (16538, 17071) |
| transient_stereo | V7 | 17.0 (B: tag value) | 0 | 4.475 | -0.021 | -0.040 | -40.279 | (16538, 17071) |
| transient_stereo | V8 | 17.0 (B: tag value) | 0 | 4.449 | -0.047 | -0.069 | -43.602 | (16538, 17071) |
| transient_stereo | V5 | 17.0 (B: tag value) | 2 | 4.524 | 0.028 | 0.010 | -22.741 | (16538, 17071) |
| transient_stereo | V5 | 17.0 (B: tag value) | 5 | 4.524 | 0.028 | 0.010 | -22.214 | (16538, 17071) |

## ViSQOL sensitivity to the lowpass (V5 -q 0, vs default lowpass)

| signal | lowpass kHz | dq mean | bytes % |
|---|---|---|---|
| music_stereo | 10.000 | -1.774 | -25.781 |
| music_stereo | 12.000 | -1.480 | -19.911 |
| music_stereo | 14.000 | -0.876 | -10.421 |
| music_stereo | 15.000 | -0.547 | -5.711 |
| music_stereo | 16.000 | -0.247 | -1.630 |
| music_stereo | 17.071 | 0.152 | 1.313 |
| music_stereo | 19.000 | 0.420 | 3.882 |
| music_dualmono | 10.000 | -1.787 | -24.067 |
| music_dualmono | 12.000 | -1.493 | -18.388 |
| music_dualmono | 14.000 | -0.882 | -9.644 |
| music_dualmono | 15.000 | -0.556 | -5.093 |
| music_dualmono | 16.000 | -0.255 | -1.446 |
| music_dualmono | 17.071 | 0.154 | 1.251 |
| music_dualmono | 19.000 | 0.437 | 3.733 |
| music_mono | 10.000 | -1.782 | -25.244 |
| music_mono | 12.000 | -1.490 | -19.253 |
| music_mono | 14.000 | -0.879 | -10.041 |
| music_mono | 15.000 | -0.554 | -5.318 |
| music_mono | 16.000 | -0.251 | -1.526 |
| music_mono | 17.071 | 0.150 | 1.298 |
| music_mono | 19.000 | 0.430 | 3.857 |
| transient_stereo | 10.000 | -0.796 | -9.189 |
| transient_stereo | 12.000 | -0.553 | -6.812 |
| transient_stereo | 14.000 | -0.273 | -3.271 |
| transient_stereo | 15.000 | -0.113 | -1.882 |
| transient_stereo | 16.000 | -0.052 | -0.568 |
| transient_stereo | 17.071 | 0.044 | 0.383 |
| transient_stereo | 19.000 | 0.101 | 1.015 |

## Reused from F14 (whole 30 s files, default lowpass; not recomputed)

| signal | family | -q | bytes | MOS-LQO |
|---|---|---|---|---|
| music_stereo | CBR128 | default | 480653 | 3.451 |
| music_stereo | VBR-V5 | default | 600802 | 3.690 |
| music_stereo | VBR-V5 | 0 | 600802 | 3.690 |
| music_stereo | VBR-V5 | 2 | 600802 | 3.690 |
| music_stereo | VBR-V5 | 4 | 600802 | 3.690 |
| music_dualmono | CBR128 | default | 480653 | 3.849 |
| music_dualmono | VBR-V5 | default | 327336 | 3.704 |
| music_dualmono | VBR-V5 | 0 | 327336 | 3.704 |
| music_dualmono | VBR-V5 | 2 | 327336 | 3.704 |
| music_dualmono | VBR-V5 | 4 | 327336 | 3.704 |
| music_mono | CBR128 | default | 480653 | 4.645 |
| music_mono | VBR-V5 | default | 306158 | 3.696 |
| music_mono | VBR-V5 | 0 | 306158 | 3.696 |
| music_mono | VBR-V5 | 2 | 306158 | 3.696 |
| music_mono | VBR-V5 | 4 | 306158 | 3.696 |
| transient_stereo | CBR128 | default | 480653 | 4.473 |
| transient_stereo | VBR-V5 | default | 367012 | 4.515 |
| transient_stereo | VBR-V5 | 0 | 367012 | 4.515 |
| transient_stereo | VBR-V5 | 2 | 367012 | 4.515 |
| transient_stereo | VBR-V5 | 4 | 367012 | 4.515 |

Cross-check (CBR 128 recomputed here vs F14):

| signal | F14 | recomputed | abs diff |
|---|---|---|---|
| music_stereo | 3.451 | 3.451 | 0.000 |
| music_dualmono | 3.849 | 3.849 | 0.000 |
| music_mono | 4.645 | 4.645 | 0.000 |
| transient_stereo | 4.473 | 4.473 | 0.000 |

