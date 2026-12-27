# Wave 2 fix round 1: photo (BS-38), agent w2f1-photo
**Result:** fixed. A crafted JPEG is refused from its bytes before decoding, at unlock and enrolment; `/api/auth/status` no longer queues behind a photo.
## Changes
- `core/images.py`: walks every marker up to the first image's end, decoding nothing. Refuses over 20 scans, over 200 segments, a second frame,
  over 12 MP, over 3 components, not 8-bit, and any coding but baseline, extended and progressive Huffman (arithmetic, lossless, hierarchical).
- `core/auth/routes.py`: status loads the face model on its own `face-load` thread. `docs/contracts.md`: the photo and status lines.
- Tests: `tests/core/test_images.py`, `tests/auth/test_photo_limits.py`, `tests/auth/jpegs.py` (made at test time), one in `test_models_face.py`.
## Decode time bound (how it was established)
No timeout: a decoding thread cannot be stopped. The bound is structural: 2 MB body, 12 MP, 3 components, 20 scans.
`logs/w2f1-photo/measure.py` timed 32 worst-case accepted files (each scan type repeated to 20, 2 MB noise, junk data, restarts, big metadata):
slowest 0.32 s in the app image on 4 CPUs, 0.45 s on the host; the walk about 1 ms. Refused files: 200 scans 1.7 s, 5000 scans 55 s (in the image).
## Runs
- `scripts/check.py`: all passed; pytest 1772 passed, 1 skipped; web 228 passed (after `npm ci` in the worktree).
- `scripts/test_models.py tests/auth`: 7 passed (real models, NASA portraits, synthetic voices).
- With the old `images.py` and `routes.py`: 36 failed, 1 error, 12 passed in the two new fake-model test files.
## Not tested
A real iPhone or webcam file (the phone-like files are built in the test); the ProBook (slower, so expect more than 0.32 s); a browser; a rebuilt full container.
## For others
- Behaviour now refused: CMYK and 12-bit JPEG (no camera or the page's canvas writes them).
- `POST /api/enroll` (signed in, not unlocking) still loads the face model on the model's thread, so it can wait behind one photo.
- The "many metadata segments" case showed no slowness with OpenCV 5.1.0 (100,000 APP1 segments: 0.02 s); the 200 limit is a precaution.
- `tests/integration/` and `docs/bugs.md` were not edited.
