# Wave 2 retest of fix round 1: bug-security (code at f2ab731, real app image on 127.0.0.1:8121, project w2r1sec)
Task: retest BS-38 (fix 96f5df4) and attack the fix. No product code changed. Faces NASA, mock Google.
**Result: BS-38 REOPENED (high, reproduced).** The scan limit is bypassed with 4 added bytes.
## BS-38 bypass (`core/images.py:54-55`)
- Repro: flat 4000x3000 progressive JPEG; after its first scan insert `FF FE 00 00` (comment, length 0); repeat the last scan
  to 2 MB (75,113 scans); POST to `/api/auth/face` with no session (a face enrolled). Script: `logs/w2r1-sec/attack.py`, `gen.py`.
- Happens: the walk accepts it; decoded 422 s at one full core. The owner's photo, sent 3 s later, was answered after 419 s.
  Face enrolment start and a third photo timed out. Same bypass at enrolment sample.
- Also bypasses: length 0 or 1 in COM, APPn (0, 1, 2, 3, 14 tried) or DNL. 1,000 scans: 5.1 s bypassed, 0.17 s refused without.
- Why: at `length < 2` the walk stops and returns the size; libjpeg skips the segment and reads all later scans.
- Should: refuse. Fix: raise on `length < 2` instead of `break`. Tried on a copy: all these refused, camera files unchanged.
- Suspected from the attempt limit, not run: 5 such photos per 15-minute lock window keep face unlock blocked for good.
## Passed (BS-38 parts)
- `auth/status`, health, PIN unlock and a typed command answered in about 0.2 s while the face thread was busy.
- Without the bypass: 34 worst accepted files (20 scans, 12 MP, restarts, noise), slowest 0.43 s on 4 CPUs.
- Memory peak 485 MiB of 3 GiB; healthy, no restart or OOM. Walk of 2 MB of FF bytes 0.025 s (host).
- Still unlock and enrol: Edge `canvas.toBlob` files; EXIF with thumbnail, XMP, extended XMP, 8-part ICC, MPF second picture,
  motion-photo and Samsung trailers, Adobe/Photoshop, progressive, restarts, grey, 444/422/440/411. Another face: 401.
## New: BS-40 low (reproduced)
A very thin JPEG (65500x1, 12000x1 or 1x12000) gives 500 `Something went wrong` at unlock and enrolment (traceback logged;
the unlock try is counted). `core/auth/models.py:82`: `cv2.resize` to a 0-pixel side, outside the `try`.
Should be 401 / 400. Fix: refuse or clamp a side that scales below 1 pixel.
## Observed, not filed
- Zero bytes between segments before the frame, or a missing end marker, are refused (no decode or as before the fix).
- 4032x3024 is over the 12 MP limit (unchanged; the page sends at most 1280 px).
- `POST /api/enroll` (face) waits behind a photo (build reported it).
## Not tested
A real iPhone, Android or webcam file (all built here); Safari/Firefox canvas; a browser page during the bomb; ProBook; full suites. Containers, volumes, network, image removed.
