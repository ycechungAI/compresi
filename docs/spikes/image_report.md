# F16–F19 · Image compression spike (T11.1)

Date: 2026-11-22 · command: `uv run python scripts/spike_image.py --limit 6 --gaussian-limit 1`

Measures only; no default or threshold was changed (agents.md §2.1 rule 6).
Corpus: `/Users/ycechung/Pictures/MID img/compress img` (6 images sampled).

## Environment and method

- Pillow 13.0.0, numpy 2.5.4, Python 3.13.18.
- Hard budget 1,000,000 bytes; minimum longest side 1024 px.
- SSIM: uniform non-overlapping tiles, RGB float32 [0,255], C1=6.50250000, C2=58.52250000, tile sizes [8, 16].
- Reported floor (not set here): 0.98.
- Quality grid [95, 85, 75, 65, 55, 45]; subsampling [0, 1, 2].
- Scales [1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.25, 0.2, 0.15].
- A few candidates also carry a Gaussian-window (11x11-equivalent) SSIM cross-check.

## F16 · 1 MB feasibility at original size

| file | pixels | source B | first q <= 1 MB | bytes | SSIM8 | SSIM16 | PSNR dB | Gaussian SSIM |
|---|---|---|---|---|---|---|---|---|
| 20180522_182937.jpg | 5312x2988 | 3456180 | none | none | none | none | none | none |
| 20180608_114424.jpg | 5312x2988 | 4245268 | none | none | none | none | none | none |
| DSC07722.JPG | 4912x3264 | 3637248 | 75 | 959058 | 0.9889 | 0.9898 | 43.5630 | 0.9734 |
| DSC07939.JPG | 4912x3264 | 3506176 | 75 | 788586 | 0.9962 | 0.9965 | 42.4970 | 0.9745 |
| DSC08021.JPG | 4912x3264 | 5865472 | none | none | none | none | none | none |
| DSC08364.JPG | 4912x3264 | 6356992 | none | none | none | none | none | none |

## F17 · quality/bytes curve (original size, subsampling 4:2:0)

### 20180522_182937.jpg (5312x2988, 3,456,180 B)

| q | bytes | SSIM8 | SSIM8 p10 | SSIM8 min | SSIM16 | PSNR dB | Gaussian SSIM | opt fallback | encode s |
|---|---|---|---|---|---|---|---|---|---|
| 95 | 5146617 | 0.9995 | 0.9987 | 0.9689 | 0.9997 | 51.6200 | - | False | 0.0780 |
| 85 | 3510174 | 0.9933 | 0.9829 | 0.9243 | 0.9951 | 42.9270 | - | False | 0.0680 |
| 75 | 2755699 | 0.9856 | 0.9656 | 0.6916 | 0.9893 | 39.1590 | - | False | 0.0640 |
| 65 | 2262681 | 0.9717 | 0.9305 | 0.6366 | 0.9790 | 36.4750 | - | False | 0.0580 |
| 55 | 1875185 | 0.9618 | 0.9050 | 0.5464 | 0.9712 | 35.4000 | - | False | 0.0550 |
| 45 | 1614401 | 0.9539 | 0.8843 | 0.4995 | 0.9654 | 34.6510 | - | False | 0.0510 |

### 20180608_114424.jpg (5312x2988, 4,245,268 B)

| q | bytes | SSIM8 | SSIM8 p10 | SSIM8 min | SSIM16 | PSNR dB | Gaussian SSIM | opt fallback | encode s |
|---|---|---|---|---|---|---|---|---|---|
| 95 | 5991138 | 0.9994 | 0.9986 | 0.9337 | 0.9996 | 46.6500 | - | False | 0.0880 |
| 85 | 4295665 | 0.9954 | 0.9902 | 0.8164 | 0.9963 | 40.0670 | - | False | 0.0810 |
| 75 | 3336085 | 0.9870 | 0.9728 | 0.7380 | 0.9894 | 35.2940 | - | False | 0.0740 |
| 65 | 2738913 | 0.9799 | 0.9585 | 0.7114 | 0.9834 | 33.4130 | - | False | 0.0660 |
| 55 | 2349233 | 0.9739 | 0.9457 | 0.6065 | 0.9784 | 32.5010 | - | False | 0.0630 |
| 45 | 2027378 | 0.9688 | 0.9357 | 0.5803 | 0.9742 | 31.7540 | - | False | 0.0600 |

### DSC07722.JPG (4912x3264, 3,637,248 B)

| q | bytes | SSIM8 | SSIM8 p10 | SSIM8 min | SSIM16 | PSNR dB | Gaussian SSIM | opt fallback | encode s |
|---|---|---|---|---|---|---|---|---|---|
| 95 | 2921067 | 0.9984 | 0.9953 | 0.9631 | 0.9986 | 51.9470 | - | False | 0.0700 |
| 85 | 1435092 | 0.9928 | 0.9810 | 0.8446 | 0.9934 | 45.4630 | - | False | 0.0560 |
| 75 | 959058 | 0.9889 | 0.9711 | 0.8225 | 0.9898 | 43.5630 | 0.9734 | False | 0.0470 |
| 65 | 715744 | 0.9854 | 0.9616 | 0.7812 | 0.9865 | 42.3150 | - | False | 0.0440 |
| 55 | 564072 | 0.9825 | 0.9543 | 0.7529 | 0.9837 | 41.4250 | - | False | 0.0410 |
| 45 | 473444 | 0.9800 | 0.9472 | 0.7484 | 0.9810 | 40.6580 | - | False | 0.0400 |

### DSC07939.JPG (4912x3264, 3,506,176 B)

| q | bytes | SSIM8 | SSIM8 p10 | SSIM8 min | SSIM16 | PSNR dB | Gaussian SSIM | opt fallback | encode s |
|---|---|---|---|---|---|---|---|---|---|
| 95 | 2621384 | 0.9989 | 0.9973 | 0.9638 | 0.9990 | 48.1780 | - | False | 0.0660 |
| 85 | 1196535 | 0.9971 | 0.9923 | 0.9310 | 0.9973 | 43.8090 | - | False | 0.0490 |
| 75 | 788586 | 0.9962 | 0.9896 | 0.9123 | 0.9965 | 42.4970 | 0.9745 | False | 0.0440 |
| 65 | 623728 | 0.9954 | 0.9875 | 0.8872 | 0.9957 | 41.5070 | - | False | 0.0410 |
| 55 | 522442 | 0.9946 | 0.9854 | 0.8688 | 0.9949 | 40.7200 | - | False | 0.0390 |
| 45 | 457275 | 0.9936 | 0.9831 | 0.7650 | 0.9939 | 39.9010 | - | False | 0.0380 |

### DSC08021.JPG (4912x3264, 5,865,472 B)

| q | bytes | SSIM8 | SSIM8 p10 | SSIM8 min | SSIM16 | PSNR dB | Gaussian SSIM | opt fallback | encode s |
|---|---|---|---|---|---|---|---|---|---|
| 95 | 4561875 | 0.9964 | 0.9922 | 0.9698 | 0.9976 | 49.4290 | - | False | 0.0840 |
| 85 | 2455463 | 0.9821 | 0.9679 | 0.8938 | 0.9875 | 41.7750 | - | False | 0.0650 |
| 75 | 1789905 | 0.9745 | 0.9553 | 0.8322 | 0.9820 | 40.1240 | - | False | 0.0580 |
| 65 | 1452443 | 0.9668 | 0.9425 | 0.7956 | 0.9763 | 38.9660 | - | False | 0.0530 |
| 55 | 1226818 | 0.9607 | 0.9320 | 0.7875 | 0.9717 | 38.1380 | - | False | 0.0510 |
| 45 | 1075204 | 0.9547 | 0.9216 | 0.7548 | 0.9671 | 37.4330 | - | False | 0.0500 |

### DSC08364.JPG (4912x3264, 6,356,992 B)

| q | bytes | SSIM8 | SSIM8 p10 | SSIM8 min | SSIM16 | PSNR dB | Gaussian SSIM | opt fallback | encode s |
|---|---|---|---|---|---|---|---|---|---|
| 95 | 4905724 | 0.9988 | 0.9971 | 0.9605 | 0.9990 | 48.3600 | - | False | 0.0890 |
| 85 | 2709469 | 0.9947 | 0.9876 | 0.8862 | 0.9955 | 41.0870 | - | False | 0.0680 |
| 75 | 1995199 | 0.9920 | 0.9809 | 0.8342 | 0.9931 | 39.3160 | - | False | 0.0610 |
| 65 | 1616790 | 0.9897 | 0.9758 | 0.8180 | 0.9911 | 38.1730 | - | False | 0.0550 |
| 55 | 1361178 | 0.9875 | 0.9706 | 0.7776 | 0.9891 | 37.2690 | - | False | 0.0530 |
| 45 | 1184456 | 0.9851 | 0.9654 | 0.7273 | 0.9870 | 36.4440 | - | False | 0.0510 |

## F19 · downscale needed to meet 1 MB at the reported floor

| file | source B | scale | output WxH | longest | >= 1024 | aspect delta | q | sub | bytes | SSIM8 | PSNR dB | Gaussian SSIM | reason |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 20180522_182937.jpg | 3456180 | 0.4000 | 2125x1195 | 2125 | True | 0.0005 | 85 | 0 | 891649 | 0.9828 | 35.6990 | 0.9710 | - |
| 20180608_114424.jpg | 4245268 | 0.3000 | 1594x896 | 1594 | True | 0.0012 | 95 | 1 | 946509 | 0.9966 | 38.1390 | 0.9910 | - |
| DSC07722.JPG | 3637248 | 1.0000 | 4912x3264 | 4912 | True | 0.0000 | 75 | 2 | 959058 | 0.9889 | 43.5630 | 0.9734 | - |
| DSC07939.JPG | 3506176 | 1.0000 | 4912x3264 | 4912 | True | 0.0000 | 75 | 0 | 977589 | 0.9968 | 43.3800 | 0.9757 | - |
| DSC08021.JPG | 5865472 | 0.3000 | 1474x979 | 1474 | True | 0.0007 | 95 | 0 | 745302 | 1.0000 | 168.1310 | 1.0000 | - |
| DSC08364.JPG | 6356992 | 0.8000 | 3930x2611 | 3930 | True | 0.0003 | 55 | 2 | 980114 | 0.9853 | 36.2150 | 0.9375 | - |

## F18 · alpha / palette / ICC preservation

| source | format | optimize | bytes | mode | alpha | ICC | colors | error |
|---|---|---|---|---|---|---|---|---|
| rgba_png | jpeg | False | - | - | - | - | - | OSError: cannot write mode RGBA as JPEG |
| rgba_png | jpeg | True | - | - | - | - | - | OSError: cannot write mode RGBA as JPEG |
| rgba_png | PNG | False | 420534 | RGBA | True | False | 119999 | - |
| rgba_png | PNG | True | 422427 | RGBA | True | False | 119999 | - |
| rgba_png | WEBP | False | 102236 | RGBA | True | True | 119907 | - |
| rgba_png | WEBP | True | 102236 | RGBA | True | True | 119907 | - |
| palette_png | jpeg | False | - | - | - | - | - | OSError: cannot write mode P as JPEG |
| palette_png | jpeg | True | - | - | - | - | - | OSError: cannot write mode P as JPEG |
| palette_png | PNG | False | 60433 | P | False | False | 16 | - |
| palette_png | PNG | True | 60433 | P | False | False | 16 | - |
| palette_png | WEBP | False | 98276 | RGB | False | True | 63993 | - |
| palette_png | WEBP | True | 98276 | RGB | False | True | 63993 | - |
| photographic_with_icc | JPEG | False | 228250 | RGB | False | True | 118275 | - |
| photographic_with_icc | jpeg | True | - | - | - | - | - | OSError: broken data stream when writing image file |
| photographic_with_icc | PNG | False | 360832 | RGB | False | False | 119539 | - |
| photographic_with_icc | PNG | True | 360831 | RGB | False | False | 119539 | - |
| photographic_with_icc | WEBP | False | 102188 | RGB | False | True | 102061 | - |
| photographic_with_icc | WEBP | True | 102188 | RGB | False | True | 102061 | - |

Photographic JPEG q85 bytes: optimize=False 192,689, optimize=True FAIL: broken data stream when writing image file.
