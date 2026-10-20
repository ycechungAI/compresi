# T0.3 step 6: LAME 3.100 vs 4.0 (2026-10-19)

```
3.100: LAME 64bits version 3.100 (http://lame.sf.net)
4.0:   LAME 64bits version 4.0 (https://lame.sourceforge.io)
```

Signals: music_stereo (pcm sha 9851e833e7d2), music_dualmono (pcm sha dc4e99d4a1c1), music_mono (pcm sha 89fdf2cc44dc), transient_stereo (pcm sha cce5c86a69ee)
Real tracks used: 0

## Part A: reference encode, 3.100 vs 4.0

| signal | -q | qval 3.100/4.0 | bytes 3.100 | bytes 4.0 | stream identical | decoded PCM (pipe) | decoded PCM (file) | stream diff bytes |
|---|---|---|---|---|---|---|---|---|
| music_stereo | default | 3/3 | 480653 | 480653 | False | bit-identical | bit-identical | 4 |
| music_stereo | 3 | 3/3 | 480653 | 480653 | False | bit-identical | bit-identical | 4 |
| music_dualmono | default | 3/3 | 480653 | 480653 | False | bit-identical | bit-identical | 1960 |
| music_dualmono | 3 | 3/3 | 480653 | 480653 | False | bit-identical | bit-identical | 1960 |
| music_mono | default | 3/3 | 480653 | 480653 | False | bit-identical | bit-identical | 12 |
| music_mono | 3 | 3/3 | 480653 | 480653 | False | bit-identical | bit-identical | 12 |
| transient_stereo | default | 3/3 | 480653 | 480653 | False | bit-identical | bit-identical | 676 |
| transient_stereo | 3 | 3/3 | 480653 | 480653 | False | bit-identical | bit-identical | 676 |

## Part B: CBR 128 / ABR 128 at -q 0, 2, 3, 4

| signal | family | -q | bytes 3.100 | bytes 4.0 | stream diff bytes | decoded PCM | MOS 3.100 | MOS 4.0 | MOS 3.100 - 4.0 | SNR 3.100 | SNR 4.0 | s 3.100 | s 4.0 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| music_stereo | CBR128 | 0 | 480653 | 480653 | 721 | bit-identical | 3.382 | 3.382 | -0.000 | 19.854 | 19.854 | 1.719 | 1.926 |
| music_stereo | CBR128 | 2 | 480653 | 480653 | 338 | bit-identical | 3.393 | 3.393 | -0.000 | 19.903 | 19.903 | 0.786 | 0.956 |
| music_stereo | CBR128 | 3 | 480653 | 480653 | 4 | bit-identical | 3.451 | 3.451 | 0.000 | 20.034 | 20.034 | 0.598 | 0.572 |
| music_stereo | CBR128 | 4 | 480653 | 480653 | 4 | bit-identical | 3.535 | 3.535 | 0.000 | 20.175 | 20.175 | 0.419 | 0.491 |
| music_stereo | ABR128 | 0 | 470016 | 470016 | 4 | bit-identical | 3.381 | 3.381 | 0.000 | 19.902 | 19.902 | 1.489 | 1.781 |
| music_stereo | ABR128 | 2 | 472775 | 472775 | 4 | bit-identical | 3.389 | 3.389 | -0.000 | 19.973 | 19.973 | 0.701 | 0.866 |
| music_stereo | ABR128 | 3 | 483590 | 483590 | 4 | bit-identical | 3.500 | 3.500 | 0.000 | 20.209 | 20.209 | 0.495 | 0.642 |
| music_stereo | ABR128 | 4 | 477823 | 477823 | 0 | bit-identical | 3.542 | 3.542 | 0.000 | 20.197 | 20.197 | 0.549 | 0.568 |
| music_dualmono | CBR128 | 0 | 480653 | 480653 | 4338 | bit-identical | 3.631 | 3.631 | -0.000 | 20.442 | 20.442 | 0.990 | 1.330 |
| music_dualmono | CBR128 | 2 | 480653 | 480653 | 4052 | bit-identical | 3.703 | 3.703 | 0.000 | 20.672 | 20.672 | 0.548 | 0.648 |
| music_dualmono | CBR128 | 3 | 480653 | 480653 | 1960 | bit-identical | 3.849 | 3.849 | -0.000 | 21.317 | 21.317 | 0.262 | 0.301 |
| music_dualmono | CBR128 | 4 | 480653 | 480653 | 1974 | bit-identical | 3.849 | 3.849 | 0.000 | 21.273 | 21.273 | 0.252 | 0.304 |
| music_dualmono | ABR128 | 0 | 287233 | 287233 | 0 | bit-identical | 3.515 | 3.515 | 0.000 | 19.986 | 19.986 | 1.088 | 1.304 |
| music_dualmono | ABR128 | 2 | 298659 | 298659 | 4 | bit-identical | 3.565 | 3.565 | 0.000 | 20.197 | 20.197 | 0.567 | 0.706 |
| music_dualmono | ABR128 | 3 | 341857 | 341857 | 4 | bit-identical | 3.785 | 3.785 | 0.000 | 21.045 | 21.045 | 0.266 | 0.304 |
| music_dualmono | ABR128 | 4 | 339868 | 339868 | 4 | bit-identical | 3.783 | 3.783 | 0.000 | 20.985 | 20.985 | 0.261 | 0.303 |
| music_mono | CBR128 | 0 | 480653 | 480653 | 3390 | DIFFERENT (1251 samples, max 212) | 4.243 | 4.243 | -0.000 | 22.044 | 22.044 | 1.017 | 1.426 |
| music_mono | CBR128 | 2 | 480653 | 480653 | 2237 | bit-identical | 4.349 | 4.349 | -0.000 | 22.244 | 22.244 | 0.460 | 0.699 |
| music_mono | CBR128 | 3 | 480653 | 480653 | 12 | bit-identical | 4.645 | 4.645 | -0.000 | 23.362 | 23.362 | 0.228 | 0.298 |
| music_mono | CBR128 | 4 | 480653 | 480653 | 12 | bit-identical | 4.645 | 4.645 | -0.000 | 23.312 | 23.312 | 0.234 | 0.237 |
| music_mono | ABR128 | 0 | 345844 | 345844 | 0 | bit-identical | 4.086 | 4.086 | -0.000 | 21.641 | 21.641 | 1.022 | 1.384 |
| music_mono | ABR128 | 2 | 377625 | 377625 | 3 | bit-identical | 4.198 | 4.198 | 0.000 | 22.074 | 22.074 | 0.530 | 0.588 |
| music_mono | ABR128 | 3 | 461985 | 461985 | 0 | bit-identical | 4.634 | 4.634 | 0.000 | 23.463 | 23.463 | 0.192 | 0.230 |
| music_mono | ABR128 | 4 | 460709 | 460709 | 0 | bit-identical | 4.633 | 4.633 | -0.000 | 23.437 | 23.437 | 0.192 | 0.246 |
| transient_stereo | CBR128 | 0 | 480653 | 480653 | 1348 | bit-identical | 4.482 | 4.482 | 0.000 | 13.194 | 13.194 | 1.594 | 2.307 |
| transient_stereo | CBR128 | 2 | 480653 | 480653 | 1142 | bit-identical | 4.486 | 4.486 | 0.000 | 13.379 | 13.379 | 0.858 | 0.875 |
| transient_stereo | CBR128 | 3 | 480653 | 480653 | 676 | bit-identical | 4.473 | 4.473 | -0.000 | 13.327 | 13.327 | 0.420 | 0.453 |
| transient_stereo | CBR128 | 4 | 480653 | 480653 | 691 | bit-identical | 4.476 | 4.476 | 0.000 | 14.170 | 14.170 | 0.358 | 0.414 |
| transient_stereo | ABR128 | 0 | 413146 | 413146 | 28 | bit-identical | 4.464 | 4.464 | -0.000 | 13.172 | 13.172 | 1.562 | 1.870 |
| transient_stereo | ABR128 | 2 | 423862 | 423862 | 27 | bit-identical | 4.495 | 4.495 | 0.000 | 13.510 | 13.510 | 0.792 | 0.990 |
| transient_stereo | ABR128 | 3 | 462149 | 462149 | 28 | bit-identical | 4.495 | 4.495 | 0.000 | 13.743 | 13.743 | 0.626 | 0.629 |
| transient_stereo | ABR128 | 4 | 457503 | 457503 | 27 | bit-identical | 4.504 | 4.504 | -0.000 | 14.364 | 14.364 | 0.426 | 0.428 |

## Part B: MOS-LQO minus the same binary's -q 4 value

### 3.100

| family | signal | -q 0 | -q 2 | -q 3 |
|---|---|---|---|---|
| CBR128 | music_dualmono | -0.218 | -0.146 | 0.000 |
| CBR128 | music_mono | -0.402 | -0.296 | 0.000 |
| CBR128 | music_stereo | -0.154 | -0.142 | -0.084 |
| CBR128 | transient_stereo | 0.007 | 0.011 | -0.002 |
| ABR128 | music_dualmono | -0.268 | -0.218 | 0.002 |
| ABR128 | music_mono | -0.547 | -0.435 | 0.001 |
| ABR128 | music_stereo | -0.162 | -0.153 | -0.042 |
| ABR128 | transient_stereo | -0.040 | -0.009 | -0.009 |

### 4.0

| family | signal | -q 0 | -q 2 | -q 3 |
|---|---|---|---|---|
| CBR128 | music_dualmono | -0.218 | -0.146 | 0.000 |
| CBR128 | music_mono | -0.402 | -0.296 | 0.000 |
| CBR128 | music_stereo | -0.154 | -0.142 | -0.084 |
| CBR128 | transient_stereo | 0.007 | 0.011 | -0.002 |
| ABR128 | music_dualmono | -0.268 | -0.218 | 0.002 |
| ABR128 | music_mono | -0.547 | -0.435 | 0.001 |
| ABR128 | music_stereo | -0.162 | -0.153 | -0.042 |
| ABR128 | transient_stereo | -0.040 | -0.009 | -0.009 |

