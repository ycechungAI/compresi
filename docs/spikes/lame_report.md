# T0.3 LAME spike raw tables (2026-10-19)

```
LAME 64bits version 4.0 (https://lame.sourceforge.io)
ffmpeg version 9.0.2 Copyright (c) 2000-2026 the FFmpeg developers
mpg123 1.33.7
3.13.16
2.5.4
macOS-27.0.1-arm64-arm-64bit-Mach-O
```

Signals: music_stereo (pcm sha 9851e833e7d2), music_dualmono (pcm sha dc4e99d4a1c1), music_mono (pcm sha 89fdf2cc44dc), transient_stereo (pcm sha cce5c86a69ee)

## F1 reference lowpass

| signal | stderr transition band | upper edge Hz | LAME-tag lowpass Hz | qval | --cbr no-op |
|---|---|---|---|---|---|
| music_stereo | (16538, 17071) | 17071 | 17000 | 3 | True |
| music_dualmono | (16538, 17071) | 17071 | 17000 | 3 | True |
| music_mono | (20094, 20627) | 20627 | 20500 | 3 | True |
| transient_stereo | (16538, 17071) | 17071 | 17000 | 3 | True |

```
Assuming raw pcm input file
LAME 4.0 64bits (https://lame.sourceforge.io)
Using polyphase lowpass filter, transition band: 16538 Hz - 17071 Hz
Encoding <stdin> to <stdout>
Encoding as 44.1 kHz j-stereo MPEG-1 Layer III (11x) 128 kbps qval=3
```

## F2 V sweep (average kbps / upper lowpass edge Hz)

### default lowpass

| V | music_dualmono | music_mono | music_stereo | transient_stereo |
|---|---|---|---|---|
| 0 | 191.4 / - | 160.6 / - | 305.2 / - | 186.2 / - |
| 0.5 | 177.2 / 22050 | 149.4 / 22050 | 288.4 / 22050 | 170.1 / 22050 |
| 1 | 157.4 / 19916 | 132.8 / 19916 | 262.3 / 19916 | 156.3 / 19916 |
| 1.5 | 143.4 / 19205 | 122.1 / 19205 | 241.8 / 19205 | 146.1 / 19205 |
| 2 | 132.7 / 19205 | 114.3 / 19205 | 226.6 / 19205 | 137.3 / 19205 |
| 2.5 | 124.4 / 18494 | 108.6 / 18494 | 216.1 / 18494 | 131.6 / 18494 |
| 3 | 118.8 / 18494 | 105.3 / 18494 | 208.8 / 18494 | 126.3 / 18494 |
| 3.5 | 109.3 / 17782 | 98.4 / 17782 | 194.8 / 17782 | 119.8 / 17782 |
| 4 | 102.5 / 17782 | 93.7 / 17782 | 184.9 / 17782 | 113.9 / 17782 |
| 4.5 | 98.1 / 17782 | 91.0 / 17782 | 179.3 / 17782 | 107.8 / 17782 |
| 5 | 87.3 / 17071 | 81.6 / 17071 | 160.2 / 17071 | 97.9 / 17071 |
| 5.5 | 84.0 / 17071 | 78.6 / 17071 | 154.4 / 17071 | 92.6 / 17071 |
| 6 | 78.8 / 17071 | 73.3 / 17071 | 143.4 / 17071 | 85.9 / 17071 |
| 6.5 | 76.1 / 16360 | 70.5 / 16360 | 137.0 / 16360 | 81.2 / 16360 |
| 7 | 69.1 / 15648 | 63.6 / 15648 | 123.1 / 15648 | 74.5 / 15648 |
| 7.5 | 68.3 / 15648 | 62.5 / 15648 | 120.8 / 15648 | 72.5 / 15648 |
| 8 | 67.3 / 15648 | 60.5 / 15648 | 118.4 / 15648 | 70.3 / 15648 |
| 8.5 | 56.7 / 11381 | 50.4 / 11381 | 98.4 / 11381 | 66.8 / 11381 |
| 9 | 47.8 / 7824 | 41.8 / 7824 | 80.8 / 7824 | 61.7 / 7824 |

### --lowpass 17

| V | music_dualmono | music_mono | music_stereo | transient_stereo |
|---|---|---|---|---|
| 0 | 161.9 / 17071 | 135.9 / 17071 | 268.6 / 17071 | 183.5 / 17071 |
| 0.5 | 152.8 / 17071 | 129.0 / 17071 | 255.6 / 17071 | 167.6 / 17071 |
| 1 | 144.0 / 17071 | 122.1 / 17071 | 242.3 / 17071 | 154.6 / 17071 |
| 1.5 | 134.3 / 17071 | 114.9 / 17071 | 228.1 / 17071 | 144.9 / 17071 |
| 2 | 124.8 / 17071 | 107.8 / 17071 | 214.1 / 17071 | 136.2 / 17071 |
| 2.5 | 119.4 / 17071 | 104.7 / 17071 | 208.0 / 17071 | 130.8 / 17071 |
| 3 | 114.4 / 17071 | 101.5 / 17071 | 201.3 / 17071 | 125.5 / 17071 |
| 3.5 | 107.4 / 17071 | 96.7 / 17071 | 191.4 / 17071 | 119.4 / 17071 |
| 4 | 100.8 / 17071 | 92.2 / 17071 | 181.9 / 17071 | 113.5 / 17071 |
| 4.5 | 96.6 / 17071 | 89.6 / 17071 | 176.5 / 17071 | 107.5 / 17071 |
| 5 | 87.3 / 17071 | 81.6 / 17071 | 160.2 / 17071 | 97.9 / 17071 |
| 5.5 | 84.0 / 17071 | 78.6 / 17071 | 154.4 / 17071 | 92.6 / 17071 |
| 6 | 78.8 / 17071 | 73.3 / 17071 | 143.4 / 17071 | 85.9 / 17071 |
| 6.5 | 77.1 / 17071 | 71.4 / 17071 | 139.0 / 17071 | 81.7 / 17071 |
| 7 | 72.1 / 17071 | 66.5 / 17071 | 129.0 / 17071 | 75.8 / 17071 |
| 7.5 | 71.2 / 17071 | 65.2 / 17071 | 126.5 / 17071 | 73.7 / 17071 |
| 8 | 70.1 / 17071 | 62.9 / 17071 | 123.8 / 17071 | 71.5 / 17071 |
| 8.5 | 69.6 / 17071 | 61.1 / 17071 | 122.7 / 17071 | 70.4 / 17071 |
| 9 | 68.8 / 17071 | 58.6 / 17071 | 121.3 / 17071 | 69.3 / 17071 |

## F3 ID3 by default

| signal | mode | output | ID3v2 header | ID3v1 tail | Xing/Info |
|---|---|---|---|---|---|
| music_stereo | -b 128 --cbr | file | False | False | Info |
| music_stereo | -b 128 --cbr | stdout | False | False | none |
| music_stereo | -V 5 | file | False | False | Xing |
| music_stereo | -V 5 | stdout | False | False | none |
| music_dualmono | -b 128 --cbr | file | False | False | Info |
| music_dualmono | -b 128 --cbr | stdout | False | False | none |
| music_dualmono | -V 5 | file | False | False | Xing |
| music_dualmono | -V 5 | stdout | False | False | none |
| music_mono | -b 128 --cbr | file | False | False | Info |
| music_mono | -b 128 --cbr | stdout | False | False | none |
| music_mono | -V 5 | file | False | False | Xing |
| music_mono | -V 5 | stdout | False | False | none |
| transient_stereo | -b 128 --cbr | file | False | False | Info |
| transient_stereo | -b 128 --cbr | stdout | False | False | none |
| transient_stereo | -V 5 | file | False | False | Xing |
| transient_stereo | -V 5 | stdout | False | False | none |

## F4 raw input / resample

| case | ffprobe | last stderr line |
|---|---|---|
| stereo raw, -m j, --resample 44.1 | {'codec_name': 'mp3', 'sample_rate': '44100', 'channels': '2', 'format_name': 'mp3'} | Encoding as 44.1 kHz j-stereo MPEG-1 Layer III VBR(q=5) |
| mono raw, -m m, --resample 44.1 | {'codec_name': 'mp3', 'sample_rate': '44100', 'channels': '1', 'format_name': 'mp3'} | Encoding as 44.1 kHz single-ch MPEG-1 Layer III VBR(q=5) |
| mono raw WITHOUT -m m | {'codec_name': 'mp3', 'sample_rate': '44100', 'channels': '2', 'format_name': 'mp3'} | Encoding as 44.1 kHz j-stereo MPEG-1 Layer III VBR(q=5) |
| -b 32 --cbr WITHOUT --resample | {'codec_name': 'mp3', 'sample_rate': '16000', 'channels': '2', 'format_name': 'mp3'} | Encoding as 16 kHz j-stereo MPEG-2 Layer III (16x)  32 kbps qval=3 |
| -b 32 --cbr with --resample | {'codec_name': 'mp3', 'sample_rate': '44100', 'channels': '2', 'format_name': 'mp3'} | Encoding as 44.1 kHz j-stereo MPEG-1 Layer III (44.1x)  32 kbps qval=3 |
| -b 64 --cbr WITHOUT --resample | {'codec_name': 'mp3', 'sample_rate': '24000', 'channels': '2', 'format_name': 'mp3'} | Encoding as 24 kHz j-stereo MPEG-2 Layer III (12x)  64 kbps qval=3 |
| -b 64 --cbr with --resample | {'codec_name': 'mp3', 'sample_rate': '44100', 'channels': '2', 'format_name': 'mp3'} | Encoding as 44.1 kHz j-stereo MPEG-1 Layer III (22x)  64 kbps qval=3 |
| -V 9 WITHOUT --resample | {'codec_name': 'mp3', 'sample_rate': '22050', 'channels': '2', 'format_name': 'mp3'} | Encoding as 22.05 kHz j-stereo MPEG-2 Layer III VBR(q=6.47451) |
| -V 9 with --resample | {'codec_name': 'mp3', 'sample_rate': '44100', 'channels': '2', 'format_name': 'mp3'} | Encoding as 44.1 kHz j-stereo MPEG-1 Layer III VBR(q=9) |
| -b 128 --cbr WITHOUT --resample | {'codec_name': 'mp3', 'sample_rate': '44100', 'channels': '2', 'format_name': 'mp3'} | Encoding as 44.1 kHz j-stereo MPEG-1 Layer III (11x) 128 kbps qval=3 |
| -b 128 --cbr with --resample | {'codec_name': 'mp3', 'sample_rate': '44100', 'channels': '2', 'format_name': 'mp3'} | Encoding as 44.1 kHz j-stereo MPEG-1 Layer III (11x) 128 kbps qval=3 |

## F5 decode alignment

| signal | len | encode | LAME out | decoder | src | decoded | diff | lag | peak corr | Xing frame |
|---|---|---|---|---|---|---|---|---|---|---|
| music_stereo | full | VBR -V5 -q0 --lowpass 17 | stdout | ffmpeg pipe (-f mp3 -i pipe:0) | 1323000 | 1324800 | 1800 | 1105 | 0.995 | False |
| music_stereo | full | VBR -V5 -q0 --lowpass 17 | stdout | ffmpeg file path | 1323000 | 1324800 | 1800 | 1105 | 0.995 | False |
| music_stereo | full | VBR -V5 -q0 --lowpass 17 | stdout | mpg123 | 1323000 | 1324800 | 1800 | 1105 | 0.995 | False |
| music_stereo | full | VBR -V5 -q0 --lowpass 17 | file | ffmpeg pipe (-f mp3 -i pipe:0) | 1323000 | 1323695 | 695 | 0 | 0.997 | True |
| music_stereo | full | VBR -V5 -q0 --lowpass 17 | file | ffmpeg file path | 1323000 | 1323000 | 0 | 0 | 0.997 | True |
| music_stereo | full | VBR -V5 -q0 --lowpass 17 | file | mpg123 | 1323000 | 1323000 | 0 | 0 | 0.997 | True |
| music_stereo | full | CBR 128 (reference) | stdout | ffmpeg pipe (-f mp3 -i pipe:0) | 1323000 | 1324800 | 1800 | 1105 | 0.994 | False |
| music_stereo | full | CBR 128 (reference) | stdout | ffmpeg file path | 1323000 | 1324800 | 1800 | 1105 | 0.994 | False |
| music_stereo | full | CBR 128 (reference) | stdout | mpg123 | 1323000 | 1324800 | 1800 | 1105 | 0.994 | False |
| music_stereo | full | CBR 128 (reference) | file | ffmpeg pipe (-f mp3 -i pipe:0) | 1323000 | 1323695 | 695 | 0 | 0.996 | True |
| music_stereo | full | CBR 128 (reference) | file | ffmpeg file path | 1323000 | 1323000 | 0 | 0 | 0.996 | True |
| music_stereo | full | CBR 128 (reference) | file | mpg123 | 1323000 | 1323000 | 0 | 0 | 0.996 | True |
| music_stereo | 10s excerpt | VBR -V5 -q0 --lowpass 17 | stdout | ffmpeg pipe (-f mp3 -i pipe:0) | 441000 | 442368 | 1368 | 1105 | 0.995 | False |
| music_stereo | 10s excerpt | VBR -V5 -q0 --lowpass 17 | stdout | ffmpeg file path | 441000 | 442368 | 1368 | 1105 | 0.995 | False |
| music_stereo | 10s excerpt | VBR -V5 -q0 --lowpass 17 | stdout | mpg123 | 441000 | 442368 | 1368 | 1105 | 0.995 | False |
| music_stereo | 10s excerpt | VBR -V5 -q0 --lowpass 17 | file | ffmpeg pipe (-f mp3 -i pipe:0) | 441000 | 441263 | 263 | 0 | 0.997 | True |
| music_stereo | 10s excerpt | VBR -V5 -q0 --lowpass 17 | file | ffmpeg file path | 441000 | 441000 | 0 | 0 | 0.997 | True |
| music_stereo | 10s excerpt | VBR -V5 -q0 --lowpass 17 | file | mpg123 | 441000 | 441000 | 0 | 0 | 0.997 | True |
| music_stereo | 10s excerpt | CBR 128 (reference) | stdout | ffmpeg pipe (-f mp3 -i pipe:0) | 441000 | 442368 | 1368 | 1105 | 0.994 | False |
| music_stereo | 10s excerpt | CBR 128 (reference) | stdout | ffmpeg file path | 441000 | 442368 | 1368 | 1105 | 0.994 | False |
| music_stereo | 10s excerpt | CBR 128 (reference) | stdout | mpg123 | 441000 | 442368 | 1368 | 1105 | 0.994 | False |
| music_stereo | 10s excerpt | CBR 128 (reference) | file | ffmpeg pipe (-f mp3 -i pipe:0) | 441000 | 441263 | 263 | 0 | 0.996 | True |
| music_stereo | 10s excerpt | CBR 128 (reference) | file | ffmpeg file path | 441000 | 441000 | 0 | 0 | 0.996 | True |
| music_stereo | 10s excerpt | CBR 128 (reference) | file | mpg123 | 441000 | 441000 | 0 | 0 | 0.996 | True |
| music_dualmono | full | VBR -V5 -q0 --lowpass 17 | stdout | ffmpeg pipe (-f mp3 -i pipe:0) | 1323000 | 1324800 | 1800 | 1105 | 0.995 | False |
| music_dualmono | full | VBR -V5 -q0 --lowpass 17 | stdout | ffmpeg file path | 1323000 | 1324800 | 1800 | 1105 | 0.995 | False |
| music_dualmono | full | VBR -V5 -q0 --lowpass 17 | stdout | mpg123 | 1323000 | 1324800 | 1800 | 1105 | 0.995 | False |
| music_dualmono | full | VBR -V5 -q0 --lowpass 17 | file | ffmpeg pipe (-f mp3 -i pipe:0) | 1323000 | 1323695 | 695 | 0 | 0.997 | True |
| music_dualmono | full | VBR -V5 -q0 --lowpass 17 | file | ffmpeg file path | 1323000 | 1323000 | 0 | 0 | 0.997 | True |
| music_dualmono | full | VBR -V5 -q0 --lowpass 17 | file | mpg123 | 1323000 | 1323000 | 0 | 0 | 0.997 | True |
| music_dualmono | full | CBR 128 (reference) | stdout | ffmpeg pipe (-f mp3 -i pipe:0) | 1323000 | 1324800 | 1800 | 1105 | 0.995 | False |
| music_dualmono | full | CBR 128 (reference) | stdout | ffmpeg file path | 1323000 | 1324800 | 1800 | 1105 | 0.995 | False |
| music_dualmono | full | CBR 128 (reference) | stdout | mpg123 | 1323000 | 1324800 | 1800 | 1105 | 0.995 | False |
| music_dualmono | full | CBR 128 (reference) | file | ffmpeg pipe (-f mp3 -i pipe:0) | 1323000 | 1323695 | 695 | 0 | 0.998 | True |
| music_dualmono | full | CBR 128 (reference) | file | ffmpeg file path | 1323000 | 1323000 | 0 | 0 | 0.998 | True |
| music_dualmono | full | CBR 128 (reference) | file | mpg123 | 1323000 | 1323000 | 0 | 0 | 0.998 | True |
| music_dualmono | 10s excerpt | VBR -V5 -q0 --lowpass 17 | stdout | ffmpeg pipe (-f mp3 -i pipe:0) | 441000 | 442368 | 1368 | 1105 | 0.995 | False |
| music_dualmono | 10s excerpt | VBR -V5 -q0 --lowpass 17 | stdout | ffmpeg file path | 441000 | 442368 | 1368 | 1105 | 0.995 | False |
| music_dualmono | 10s excerpt | VBR -V5 -q0 --lowpass 17 | stdout | mpg123 | 441000 | 442368 | 1368 | 1105 | 0.995 | False |
| music_dualmono | 10s excerpt | VBR -V5 -q0 --lowpass 17 | file | ffmpeg pipe (-f mp3 -i pipe:0) | 441000 | 441263 | 263 | 0 | 0.997 | True |
| music_dualmono | 10s excerpt | VBR -V5 -q0 --lowpass 17 | file | ffmpeg file path | 441000 | 441000 | 0 | 0 | 0.997 | True |
| music_dualmono | 10s excerpt | VBR -V5 -q0 --lowpass 17 | file | mpg123 | 441000 | 441000 | 0 | 0 | 0.997 | True |
| music_dualmono | 10s excerpt | CBR 128 (reference) | stdout | ffmpeg pipe (-f mp3 -i pipe:0) | 441000 | 442368 | 1368 | 1105 | 0.995 | False |
| music_dualmono | 10s excerpt | CBR 128 (reference) | stdout | ffmpeg file path | 441000 | 442368 | 1368 | 1105 | 0.995 | False |
| music_dualmono | 10s excerpt | CBR 128 (reference) | stdout | mpg123 | 441000 | 442368 | 1368 | 1105 | 0.995 | False |
| music_dualmono | 10s excerpt | CBR 128 (reference) | file | ffmpeg pipe (-f mp3 -i pipe:0) | 441000 | 441263 | 263 | 0 | 0.998 | True |
| music_dualmono | 10s excerpt | CBR 128 (reference) | file | ffmpeg file path | 441000 | 441000 | 0 | 0 | 0.998 | True |
| music_dualmono | 10s excerpt | CBR 128 (reference) | file | mpg123 | 441000 | 441000 | 0 | 0 | 0.998 | True |
| music_mono | full | VBR -V5 -q0 --lowpass 17 | stdout | ffmpeg pipe (-f mp3 -i pipe:0) | 1323000 | 1324800 | 1800 | 1105 | 0.995 | False |
| music_mono | full | VBR -V5 -q0 --lowpass 17 | stdout | ffmpeg file path | 1323000 | 1324800 | 1800 | 1105 | 0.995 | False |
| music_mono | full | VBR -V5 -q0 --lowpass 17 | stdout | mpg123 | 1323000 | 1324800 | 1800 | 1105 | 0.995 | False |
| music_mono | full | VBR -V5 -q0 --lowpass 17 | file | ffmpeg pipe (-f mp3 -i pipe:0) | 1323000 | 1323695 | 695 | 0 | 0.997 | True |
| music_mono | full | VBR -V5 -q0 --lowpass 17 | file | ffmpeg file path | 1323000 | 1323000 | 0 | 0 | 0.997 | True |
| music_mono | full | VBR -V5 -q0 --lowpass 17 | file | mpg123 | 1323000 | 1323000 | 0 | 0 | 0.997 | True |
| music_mono | full | CBR 128 (reference) | stdout | ffmpeg pipe (-f mp3 -i pipe:0) | 1323000 | 1324800 | 1800 | 1105 | 0.997 | False |
| music_mono | full | CBR 128 (reference) | stdout | ffmpeg file path | 1323000 | 1324800 | 1800 | 1105 | 0.997 | False |
| music_mono | full | CBR 128 (reference) | stdout | mpg123 | 1323000 | 1324800 | 1800 | 1105 | 0.997 | False |
| music_mono | full | CBR 128 (reference) | file | ffmpeg pipe (-f mp3 -i pipe:0) | 1323000 | 1323695 | 695 | 0 | 0.999 | True |
| music_mono | full | CBR 128 (reference) | file | ffmpeg file path | 1323000 | 1323000 | 0 | 0 | 0.999 | True |
| music_mono | full | CBR 128 (reference) | file | mpg123 | 1323000 | 1323000 | 0 | 0 | 0.999 | True |
| music_mono | 10s excerpt | VBR -V5 -q0 --lowpass 17 | stdout | ffmpeg pipe (-f mp3 -i pipe:0) | 441000 | 442368 | 1368 | 1105 | 0.995 | False |
| music_mono | 10s excerpt | VBR -V5 -q0 --lowpass 17 | stdout | ffmpeg file path | 441000 | 442368 | 1368 | 1105 | 0.995 | False |
| music_mono | 10s excerpt | VBR -V5 -q0 --lowpass 17 | stdout | mpg123 | 441000 | 442368 | 1368 | 1105 | 0.995 | False |
| music_mono | 10s excerpt | VBR -V5 -q0 --lowpass 17 | file | ffmpeg pipe (-f mp3 -i pipe:0) | 441000 | 441263 | 263 | 0 | 0.997 | True |
| music_mono | 10s excerpt | VBR -V5 -q0 --lowpass 17 | file | ffmpeg file path | 441000 | 441000 | 0 | 0 | 0.997 | True |
| music_mono | 10s excerpt | VBR -V5 -q0 --lowpass 17 | file | mpg123 | 441000 | 441000 | 0 | 0 | 0.997 | True |
| music_mono | 10s excerpt | CBR 128 (reference) | stdout | ffmpeg pipe (-f mp3 -i pipe:0) | 441000 | 442368 | 1368 | 1105 | 0.997 | False |
| music_mono | 10s excerpt | CBR 128 (reference) | stdout | ffmpeg file path | 441000 | 442368 | 1368 | 1105 | 0.997 | False |
| music_mono | 10s excerpt | CBR 128 (reference) | stdout | mpg123 | 441000 | 442368 | 1368 | 1105 | 0.997 | False |
| music_mono | 10s excerpt | CBR 128 (reference) | file | ffmpeg pipe (-f mp3 -i pipe:0) | 441000 | 441263 | 263 | 0 | 0.999 | True |
| music_mono | 10s excerpt | CBR 128 (reference) | file | ffmpeg file path | 441000 | 441000 | 0 | 0 | 0.999 | True |
| music_mono | 10s excerpt | CBR 128 (reference) | file | mpg123 | 441000 | 441000 | 0 | 0 | 0.999 | True |
| transient_stereo | full | VBR -V5 -q0 --lowpass 17 | stdout | ffmpeg pipe (-f mp3 -i pipe:0) | 1323000 | 1324800 | 1800 | 1105 | 0.976 | False |
| transient_stereo | full | VBR -V5 -q0 --lowpass 17 | stdout | ffmpeg file path | 1323000 | 1324800 | 1800 | 1105 | 0.976 | False |
| transient_stereo | full | VBR -V5 -q0 --lowpass 17 | stdout | mpg123 | 1323000 | 1324800 | 1800 | 1105 | 0.976 | False |
| transient_stereo | full | VBR -V5 -q0 --lowpass 17 | file | ffmpeg pipe (-f mp3 -i pipe:0) | 1323000 | 1323695 | 695 | 0 | 0.982 | True |
| transient_stereo | full | VBR -V5 -q0 --lowpass 17 | file | ffmpeg file path | 1323000 | 1323000 | 0 | 0 | 0.982 | True |
| transient_stereo | full | VBR -V5 -q0 --lowpass 17 | file | mpg123 | 1323000 | 1323000 | 0 | 0 | 0.982 | True |
| transient_stereo | full | CBR 128 (reference) | stdout | ffmpeg pipe (-f mp3 -i pipe:0) | 1323000 | 1324800 | 1800 | 1105 | 0.970 | False |
| transient_stereo | full | CBR 128 (reference) | stdout | ffmpeg file path | 1323000 | 1324800 | 1800 | 1105 | 0.970 | False |
| transient_stereo | full | CBR 128 (reference) | stdout | mpg123 | 1323000 | 1324800 | 1800 | 1105 | 0.970 | False |
| transient_stereo | full | CBR 128 (reference) | file | ffmpeg pipe (-f mp3 -i pipe:0) | 1323000 | 1323695 | 695 | 0 | 0.976 | True |
| transient_stereo | full | CBR 128 (reference) | file | ffmpeg file path | 1323000 | 1323000 | 0 | 0 | 0.976 | True |
| transient_stereo | full | CBR 128 (reference) | file | mpg123 | 1323000 | 1323000 | 0 | 0 | 0.976 | True |
| transient_stereo | 10s excerpt | VBR -V5 -q0 --lowpass 17 | stdout | ffmpeg pipe (-f mp3 -i pipe:0) | 441000 | 442368 | 1368 | 1105 | 0.974 | False |
| transient_stereo | 10s excerpt | VBR -V5 -q0 --lowpass 17 | stdout | ffmpeg file path | 441000 | 442368 | 1368 | 1105 | 0.974 | False |
| transient_stereo | 10s excerpt | VBR -V5 -q0 --lowpass 17 | stdout | mpg123 | 441000 | 442368 | 1368 | 1105 | 0.974 | False |
| transient_stereo | 10s excerpt | VBR -V5 -q0 --lowpass 17 | file | ffmpeg pipe (-f mp3 -i pipe:0) | 441000 | 441263 | 263 | 0 | 0.977 | True |
| transient_stereo | 10s excerpt | VBR -V5 -q0 --lowpass 17 | file | ffmpeg file path | 441000 | 441000 | 0 | 0 | 0.977 | True |
| transient_stereo | 10s excerpt | VBR -V5 -q0 --lowpass 17 | file | mpg123 | 441000 | 441000 | 0 | 0 | 0.977 | True |
| transient_stereo | 10s excerpt | CBR 128 (reference) | stdout | ffmpeg pipe (-f mp3 -i pipe:0) | 441000 | 442368 | 1368 | 1105 | 0.968 | False |
| transient_stereo | 10s excerpt | CBR 128 (reference) | stdout | ffmpeg file path | 441000 | 442368 | 1368 | 1105 | 0.968 | False |
| transient_stereo | 10s excerpt | CBR 128 (reference) | stdout | mpg123 | 441000 | 442368 | 1368 | 1105 | 0.968 | False |
| transient_stereo | 10s excerpt | CBR 128 (reference) | file | ffmpeg pipe (-f mp3 -i pipe:0) | 441000 | 441263 | 263 | 0 | 0.971 | True |
| transient_stereo | 10s excerpt | CBR 128 (reference) | file | ffmpeg file path | 441000 | 441000 | 0 | 0 | 0.971 | True |
| transient_stereo | 10s excerpt | CBR 128 (reference) | file | mpg123 | 441000 | 441000 | 0 | 0 | 0.971 | True |

## F13 Xing/Info counts (file output)

| signal | mode | tag | scanned frames | xing frames | == scanned-1 | xing bytes | file bytes | == file | LAME music_len | delay | padding |
|---|---|---|---|---|---|---|---|---|---|---|---|
| music_stereo | CBR128 | Info | 1151 | 1150 | True | 481070 | 481070 | True | 481070 | 576 | 1224 |
| music_stereo | V5 | Xing | 1151 | 1150 | True | 601219 | 601219 | True | 601219 | 576 | 1224 |
| music_stereo | V0 | Xing | 1151 | 1150 | True | 1145006 | 1145006 | True | 1145006 | 576 | 1224 |
| music_stereo | V9 | Xing | 1151 | 1150 | True | 303563 | 303563 | True | 303563 | 576 | 1224 |
| music_dualmono | CBR128 | Info | 1151 | 1150 | True | 481070 | 481070 | True | 481070 | 576 | 1224 |
| music_dualmono | V5 | Xing | 1151 | 1150 | True | 327753 | 327753 | True | 327753 | 576 | 1224 |
| music_dualmono | V0 | Xing | 1151 | 1150 | True | 718298 | 718298 | True | 718298 | 576 | 1224 |
| music_dualmono | V9 | Xing | 1151 | 1150 | True | 179518 | 179518 | True | 179518 | 576 | 1224 |
| music_mono | CBR128 | Info | 1151 | 1150 | True | 481070 | 481070 | True | 481070 | 576 | 1224 |
| music_mono | V5 | Xing | 1151 | 1150 | True | 306575 | 306575 | True | 306575 | 576 | 1224 |
| music_mono | V0 | Xing | 1151 | 1150 | True | 602656 | 602656 | True | 602656 | 576 | 1224 |
| music_mono | V9 | Xing | 1151 | 1150 | True | 157020 | 157020 | True | 157020 | 576 | 1224 |
| transient_stereo | CBR128 | Info | 1151 | 1150 | True | 481070 | 481070 | True | 481070 | 576 | 1224 |
| transient_stereo | V5 | Xing | 1151 | 1150 | True | 367429 | 367429 | True | 367429 | 576 | 1224 |
| transient_stereo | V0 | Xing | 1151 | 1150 | True | 698772 | 698772 | True | 698772 | 576 | 1224 |
| transient_stereo | V9 | Xing | 1151 | 1150 | True | 231641 | 231641 | True | 231641 | 576 | 1224 |

## F10 -q vs bytes/time (default lowpass, stdout, --noreplaygain)

| signal | mode | -q | bytes | kbps | encode s (median of 3) | x realtime | same stream as previous -q |
|---|---|---|---|---|---|---|---|
| music_stereo | VBR -V2 | 0 | 849629 | 226.568 | 0.344 | 87.323 | False |
| music_stereo | VBR -V2 | 1 | 849629 | 226.568 | 0.343 | 87.344 | True |
| music_stereo | VBR -V2 | 2 | 849629 | 226.568 | 0.346 | 86.824 | True |
| music_stereo | VBR -V2 | 3 | 849629 | 226.568 | 0.343 | 87.562 | True |
| music_stereo | VBR -V2 | 4 | 849629 | 226.568 | 0.343 | 87.394 | True |
| music_stereo | VBR -V2 | 5 | 857509 | 228.669 | 0.279 | 107.697 | False |
| music_stereo | VBR -V5 | 0 | 600802 | 160.214 | 0.305 | 98.421 | False |
| music_stereo | VBR -V5 | 1 | 600802 | 160.214 | 0.306 | 97.886 | True |
| music_stereo | VBR -V5 | 2 | 600802 | 160.214 | 0.309 | 97.216 | True |
| music_stereo | VBR -V5 | 3 | 600802 | 160.214 | 0.306 | 98.145 | True |
| music_stereo | VBR -V5 | 4 | 600802 | 160.214 | 0.306 | 97.927 | True |
| music_stereo | VBR -V5 | 5 | 605190 | 161.384 | 0.272 | 110.192 | False |
| music_stereo | VBR -V7 | 0 | 461508 | 123.069 | 0.278 | 107.759 | False |
| music_stereo | VBR -V7 | 1 | 461508 | 123.069 | 0.279 | 107.336 | True |
| music_stereo | VBR -V7 | 2 | 461508 | 123.069 | 0.277 | 108.172 | True |
| music_stereo | VBR -V7 | 3 | 461508 | 123.069 | 0.282 | 106.234 | True |
| music_stereo | VBR -V7 | 4 | 461508 | 123.069 | 0.278 | 107.761 | True |
| music_stereo | VBR -V7 | 5 | 465248 | 124.066 | 0.257 | 116.627 | False |
| music_stereo | CBR 128 | 0 | 480653 | 128.174 | 1.813 | 16.550 | False |
| music_stereo | CBR 128 | 1 | 480653 | 128.174 | 1.291 | 23.245 | False |
| music_stereo | CBR 128 | 2 | 480653 | 128.174 | 0.768 | 39.088 | False |
| music_stereo | CBR 128 | 3 | 480653 | 128.174 | 0.450 | 66.702 | False |
| music_stereo | CBR 128 | 4 | 480653 | 128.174 | 0.409 | 73.438 | False |
| music_stereo | CBR 128 | 5 | 480653 | 128.174 | 0.387 | 77.529 | False |
| music_stereo | VBR -V5 | 0 +replaygain | 600802 | 160.214 | 0.334 | 89.820 | None |
| music_dualmono | VBR -V2 | 0 | 497715 | 132.724 | 0.234 | 128.133 | False |
| music_dualmono | VBR -V2 | 1 | 497715 | 132.724 | 0.235 | 127.773 | True |
| music_dualmono | VBR -V2 | 2 | 497715 | 132.724 | 0.234 | 128.114 | True |
| music_dualmono | VBR -V2 | 3 | 497715 | 132.724 | 0.235 | 127.827 | True |
| music_dualmono | VBR -V2 | 4 | 497715 | 132.724 | 0.235 | 127.921 | True |
| music_dualmono | VBR -V2 | 5 | 502219 | 133.925 | 0.196 | 153.213 | False |
| music_dualmono | VBR -V5 | 0 | 327336 | 87.290 | 0.208 | 144.321 | False |
| music_dualmono | VBR -V5 | 1 | 327336 | 87.290 | 0.208 | 144.404 | True |
| music_dualmono | VBR -V5 | 2 | 327336 | 87.290 | 0.208 | 143.935 | True |
| music_dualmono | VBR -V5 | 3 | 327336 | 87.290 | 0.207 | 144.784 | True |
| music_dualmono | VBR -V5 | 4 | 327336 | 87.290 | 0.207 | 144.609 | True |
| music_dualmono | VBR -V5 | 5 | 329861 | 87.963 | 0.188 | 159.548 | False |
| music_dualmono | VBR -V7 | 0 | 259187 | 69.117 | 0.194 | 154.895 | False |
| music_dualmono | VBR -V7 | 1 | 259187 | 69.117 | 0.194 | 154.675 | True |
| music_dualmono | VBR -V7 | 2 | 259187 | 69.117 | 0.193 | 155.096 | True |
| music_dualmono | VBR -V7 | 3 | 259187 | 69.117 | 0.194 | 155.011 | True |
| music_dualmono | VBR -V7 | 4 | 259187 | 69.117 | 0.193 | 155.149 | True |
| music_dualmono | VBR -V7 | 5 | 261372 | 69.699 | 0.180 | 166.873 | False |
| music_dualmono | CBR 128 | 0 | 480653 | 128.174 | 1.305 | 22.984 | False |
| music_dualmono | CBR 128 | 1 | 480653 | 128.174 | 0.653 | 45.948 | False |
| music_dualmono | CBR 128 | 2 | 480653 | 128.174 | 0.602 | 49.810 | False |
| music_dualmono | CBR 128 | 3 | 480653 | 128.174 | 0.256 | 117.311 | False |
| music_dualmono | CBR 128 | 4 | 480653 | 128.174 | 0.251 | 119.457 | False |
| music_dualmono | CBR 128 | 5 | 480653 | 128.174 | 0.209 | 143.725 | False |
| music_dualmono | VBR -V5 | 0 +replaygain | 327336 | 87.290 | 0.236 | 126.880 | None |
| music_mono | VBR -V2 | 0 | 428514 | 114.270 | 0.155 | 193.670 | False |
| music_mono | VBR -V2 | 1 | 428514 | 114.270 | 0.155 | 193.771 | True |
| music_mono | VBR -V2 | 2 | 428514 | 114.270 | 0.156 | 192.409 | True |
| music_mono | VBR -V2 | 3 | 428514 | 114.270 | 0.155 | 193.351 | True |
| music_mono | VBR -V2 | 4 | 428514 | 114.270 | 0.154 | 195.009 | True |
| music_mono | VBR -V2 | 5 | 432963 | 115.457 | 0.120 | 250.244 | False |
| music_mono | VBR -V5 | 0 | 306158 | 81.642 | 0.135 | 222.414 | False |
| music_mono | VBR -V5 | 1 | 306158 | 81.642 | 0.136 | 220.601 | True |
| music_mono | VBR -V5 | 2 | 306158 | 81.642 | 0.135 | 221.524 | True |
| music_mono | VBR -V5 | 3 | 306158 | 81.642 | 0.135 | 221.680 | True |
| music_mono | VBR -V5 | 4 | 306158 | 81.642 | 0.136 | 220.528 | True |
| music_mono | VBR -V5 | 5 | 308726 | 82.327 | 0.115 | 260.295 | False |
| music_mono | VBR -V7 | 0 | 238472 | 63.593 | 0.122 | 246.668 | False |
| music_mono | VBR -V7 | 1 | 238472 | 63.593 | 0.122 | 246.615 | True |
| music_mono | VBR -V7 | 2 | 238472 | 63.593 | 0.122 | 246.539 | True |
| music_mono | VBR -V7 | 3 | 238472 | 63.593 | 0.123 | 244.359 | True |
| music_mono | VBR -V7 | 4 | 238472 | 63.593 | 0.122 | 245.747 | True |
| music_mono | VBR -V7 | 5 | 240593 | 64.158 | 0.108 | 276.781 | False |
| music_mono | CBR 128 | 0 | 480653 | 128.174 | 1.346 | 22.294 | False |
| music_mono | CBR 128 | 1 | 480653 | 128.174 | 0.558 | 53.741 | False |
| music_mono | CBR 128 | 2 | 480653 | 128.174 | 0.558 | 53.785 | False |
| music_mono | CBR 128 | 3 | 480653 | 128.174 | 0.195 | 154.028 | False |
| music_mono | CBR 128 | 4 | 480653 | 128.174 | 0.190 | 157.859 | False |
| music_mono | CBR 128 | 5 | 480653 | 128.174 | 0.144 | 208.961 | False |
| music_mono | VBR -V5 | 0 +replaygain | 306158 | 81.642 | 0.166 | 180.246 | None |
| transient_stereo | VBR -V2 | 0 | 514742 | 137.265 | 0.235 | 127.649 | False |
| transient_stereo | VBR -V2 | 1 | 514742 | 137.265 | 0.235 | 127.437 | True |
| transient_stereo | VBR -V2 | 2 | 514742 | 137.265 | 0.235 | 127.729 | True |
| transient_stereo | VBR -V2 | 3 | 514742 | 137.265 | 0.235 | 127.543 | True |
| transient_stereo | VBR -V2 | 4 | 514742 | 137.265 | 0.237 | 126.406 | True |
| transient_stereo | VBR -V2 | 5 | 518920 | 138.379 | 0.206 | 145.372 | False |
| transient_stereo | VBR -V5 | 0 | 367012 | 97.870 | 0.220 | 136.669 | False |
| transient_stereo | VBR -V5 | 1 | 367012 | 97.870 | 0.217 | 138.522 | True |
| transient_stereo | VBR -V5 | 2 | 367012 | 97.870 | 0.217 | 138.449 | True |
| transient_stereo | VBR -V5 | 3 | 367012 | 97.870 | 0.217 | 138.081 | True |
| transient_stereo | VBR -V5 | 4 | 367012 | 97.870 | 0.218 | 137.683 | True |
| transient_stereo | VBR -V5 | 5 | 369416 | 98.511 | 0.197 | 152.290 | False |
| transient_stereo | VBR -V7 | 0 | 279247 | 74.466 | 0.201 | 149.165 | False |
| transient_stereo | VBR -V7 | 1 | 279247 | 74.466 | 0.203 | 147.713 | True |
| transient_stereo | VBR -V7 | 2 | 279247 | 74.466 | 0.203 | 147.760 | True |
| transient_stereo | VBR -V7 | 3 | 279247 | 74.466 | 0.202 | 148.656 | True |
| transient_stereo | VBR -V7 | 4 | 279247 | 74.466 | 0.204 | 147.042 | True |
| transient_stereo | VBR -V7 | 5 | 281364 | 75.030 | 0.188 | 159.497 | False |
| transient_stereo | CBR 128 | 0 | 480653 | 128.174 | 1.802 | 16.651 | False |
| transient_stereo | CBR 128 | 1 | 480653 | 128.174 | 1.018 | 29.478 | False |
| transient_stereo | CBR 128 | 2 | 480653 | 128.174 | 0.696 | 43.119 | False |
| transient_stereo | CBR 128 | 3 | 480653 | 128.174 | 0.366 | 81.862 | False |
| transient_stereo | CBR 128 | 4 | 480653 | 128.174 | 0.345 | 86.854 | False |
| transient_stereo | CBR 128 | 5 | 480653 | 128.174 | 0.319 | 94.118 | False |
| transient_stereo | VBR -V5 | 0 +replaygain | 367012 | 97.870 | 0.246 | 122.088 | None |

## F14 step 1: which -q is the default for -b 128?

- music_stereo: stderr qval=3; identical-stream groups: [['default', 'q3'], ['q0'], ['q1'], ['q2'], ['q4'], ['q5', 'q6'], ['q7', 'q8', 'q9']]; default==q3 stream: True, decoded PCM: True
- music_dualmono: stderr qval=3; identical-stream groups: [['default', 'q3'], ['q0'], ['q1'], ['q2'], ['q4'], ['q5', 'q6'], ['q7', 'q8', 'q9']]; default==q3 stream: True, decoded PCM: True
- music_mono: stderr qval=3; identical-stream groups: [['default', 'q3'], ['q0'], ['q1'], ['q2'], ['q4'], ['q5', 'q6'], ['q7', 'q8', 'q9']]; default==q3 stream: True, decoded PCM: True
- transient_stereo: stderr qval=3; identical-stream groups: [['default', 'q3'], ['q0'], ['q1'], ['q2'], ['q4'], ['q5', 'q6'], ['q7', 'q8', 'q9']]; default==q3 stream: True, decoded PCM: True

## F14 q/bytes table

| signal | family | -q | bytes | kbps | ViSQOL MOS-LQO | SNR dB | HF LSD dB (12-16.3k) |
|---|---|---|---|---|---|---|---|
| music_stereo | CBR128 | default | 480653 | 128.174 | 3.451 | 20.034 | 6.664 |
| music_stereo | CBR128 | 0 | 480653 | 128.174 | 3.382 | 19.854 | 6.519 |
| music_stereo | CBR128 | 2 | 480653 | 128.174 | 3.393 | 19.903 | 6.425 |
| music_stereo | CBR128 | 3 | 480653 | 128.174 | 3.451 | 20.034 | 6.664 |
| music_stereo | CBR128 | 4 | 480653 | 128.174 | 3.535 | 20.175 | 5.484 |
| music_stereo | CBR128 | 5 | 480653 | 128.174 | 3.530 | 20.149 | 5.481 |
| music_stereo | ABR128 | default | 483590 | 128.957 | 3.500 | 20.209 | 5.683 |
| music_stereo | ABR128 | 0 | 470016 | 125.338 | 3.381 | 19.902 | 6.064 |
| music_stereo | ABR128 | 2 | 472775 | 126.073 | 3.389 | 19.973 | 5.978 |
| music_stereo | ABR128 | 3 | 483590 | 128.957 | 3.500 | 20.209 | 5.683 |
| music_stereo | ABR128 | 4 | 477823 | 127.419 | 3.542 | 20.197 | 5.416 |
| music_stereo | VBR-V5 | default | 600802 | 160.214 | 3.690 | 22.423 | 2.736 |
| music_stereo | VBR-V5 | 0 | 600802 | 160.214 | 3.690 | 22.423 | 2.736 |
| music_stereo | VBR-V5 | 2 | 600802 | 160.214 | 3.690 | 22.423 | 2.736 |
| music_stereo | VBR-V5 | 4 | 600802 | 160.214 | 3.690 | 22.423 | 2.736 |
| music_dualmono | CBR128 | default | 480653 | 128.174 | 3.849 | 21.317 | 2.976 |
| music_dualmono | CBR128 | 0 | 480653 | 128.174 | 3.631 | 20.442 | 4.252 |
| music_dualmono | CBR128 | 2 | 480653 | 128.174 | 3.703 | 20.672 | 3.989 |
| music_dualmono | CBR128 | 3 | 480653 | 128.174 | 3.849 | 21.317 | 2.976 |
| music_dualmono | CBR128 | 4 | 480653 | 128.174 | 3.849 | 21.273 | 3.142 |
| music_dualmono | CBR128 | 5 | 480653 | 128.174 | 3.847 | 21.271 | 3.146 |
| music_dualmono | ABR128 | default | 341857 | 91.162 | 3.785 | 21.045 | 3.540 |
| music_dualmono | ABR128 | 0 | 287233 | 76.595 | 3.515 | 19.986 | 5.105 |
| music_dualmono | ABR128 | 2 | 298659 | 79.642 | 3.565 | 20.197 | 4.896 |
| music_dualmono | ABR128 | 3 | 341857 | 91.162 | 3.785 | 21.045 | 3.540 |
| music_dualmono | ABR128 | 4 | 339868 | 90.631 | 3.783 | 20.985 | 3.690 |
| music_dualmono | VBR-V5 | default | 327336 | 87.290 | 3.704 | 22.447 | 2.601 |
| music_dualmono | VBR-V5 | 0 | 327336 | 87.290 | 3.704 | 22.447 | 2.601 |
| music_dualmono | VBR-V5 | 2 | 327336 | 87.290 | 3.704 | 22.447 | 2.601 |
| music_dualmono | VBR-V5 | 4 | 327336 | 87.290 | 3.704 | 22.447 | 2.601 |
| music_mono | CBR128 | default | 480653 | 128.174 | 4.645 | 23.362 | 2.132 |
| music_mono | CBR128 | 0 | 480653 | 128.174 | 4.243 | 22.044 | 4.007 |
| music_mono | CBR128 | 2 | 480653 | 128.174 | 4.349 | 22.244 | 3.659 |
| music_mono | CBR128 | 3 | 480653 | 128.174 | 4.645 | 23.362 | 2.132 |
| music_mono | CBR128 | 4 | 480653 | 128.174 | 4.645 | 23.312 | 2.261 |
| music_mono | CBR128 | 5 | 480653 | 128.174 | 4.642 | 23.306 | 2.252 |
| music_mono | ABR128 | default | 461985 | 123.196 | 4.634 | 23.463 | 1.865 |
| music_mono | ABR128 | 0 | 345844 | 92.225 | 4.086 | 21.641 | 3.995 |
| music_mono | ABR128 | 2 | 377625 | 100.700 | 4.198 | 22.074 | 3.453 |
| music_mono | ABR128 | 3 | 461985 | 123.196 | 4.634 | 23.463 | 1.865 |
| music_mono | ABR128 | 4 | 460709 | 122.856 | 4.633 | 23.437 | 1.926 |
| music_mono | VBR-V5 | default | 306158 | 81.642 | 3.696 | 22.427 | 2.602 |
| music_mono | VBR-V5 | 0 | 306158 | 81.642 | 3.696 | 22.427 | 2.602 |
| music_mono | VBR-V5 | 2 | 306158 | 81.642 | 3.696 | 22.427 | 2.602 |
| music_mono | VBR-V5 | 4 | 306158 | 81.642 | 3.696 | 22.427 | 2.602 |
| transient_stereo | CBR128 | default | 480653 | 128.174 | 4.473 | 13.327 | nan |
| transient_stereo | CBR128 | 0 | 480653 | 128.174 | 4.482 | 13.194 | nan |
| transient_stereo | CBR128 | 2 | 480653 | 128.174 | 4.486 | 13.379 | nan |
| transient_stereo | CBR128 | 3 | 480653 | 128.174 | 4.473 | 13.327 | nan |
| transient_stereo | CBR128 | 4 | 480653 | 128.174 | 4.476 | 14.170 | nan |
| transient_stereo | CBR128 | 5 | 480653 | 128.174 | 4.474 | 14.150 | nan |
| transient_stereo | ABR128 | default | 462149 | 123.240 | 4.495 | 13.743 | nan |
| transient_stereo | ABR128 | 0 | 413146 | 110.172 | 4.464 | 13.172 | nan |
| transient_stereo | ABR128 | 2 | 423862 | 113.030 | 4.495 | 13.510 | nan |
| transient_stereo | ABR128 | 3 | 462149 | 123.240 | 4.495 | 13.743 | nan |
| transient_stereo | ABR128 | 4 | 457503 | 122.001 | 4.504 | 14.364 | nan |
| transient_stereo | VBR-V5 | default | 367012 | 97.870 | 4.515 | 14.461 | nan |
| transient_stereo | VBR-V5 | 0 | 367012 | 97.870 | 4.515 | 14.461 | nan |
| transient_stereo | VBR-V5 | 2 | 367012 | 97.870 | 4.515 | 14.461 | nan |
| transient_stereo | VBR-V5 | 4 | 367012 | 97.870 | 4.515 | 14.461 | nan |

## F14 mechanical reading (delta MOS vs -q 4, same family)

- CBR128: n=4; default/q3/q2 below q4 by >0.05: [('music_dualmono', '2', -0.14630183791586404), ('music_mono', '2', -0.2956752693776705), ('music_stereo', 'default', -0.083970868667397), ('music_stereo', '2', -0.14226319790366926), ('music_stereo', '3', -0.08397086866736903)]; items below q4 per setting: {'default': 2, '3': 2, '2': 3, '0': 3, '5': 4}
- ABR128: n=4; default/q3/q2 below q4 by >0.05: [('music_dualmono', '2', -0.21756294363471618), ('music_mono', '2', -0.43467012166824226), ('music_stereo', '2', -0.1530305852099496)]; items below q4 per setting: {'default': 2, '3': 2, '2': 4, '0': 4, '5': 0}
- VBR-V5: n=4; default/q3/q2 below q4 by >0.05: none; items below q4 per setting: {'default': 2, '3': 0, '2': 2, '0': 2, '5': 0}

