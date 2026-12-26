# fix1-runtime (wave 1, fix round 1)

**Result:** BS-24, BL-32, BL-38, BL-39 (= TI-01), BL-40, BS-04, BS-28 fixed; 12 MP helper `core/images.py` added. Commits 8eb1479, db333f6.

## Runs (Windows laptop, other agents running)
- Before the fixes: the new tests, `test_notes_gaps.py` and the TI-01 integration test: 31 failed, 17 passed (audio and image parts left out or broken).
  Audio tests rerun against the old `core/audio.py`: 5 failed, 1 passed (the normal-case one). Image tests only failed as "no module": new code.
- After: `pytest tests -n 4`: 889 passed, 5 failed. ruff check, format --check, mypy (94 files): clean.
- The 5 failures are not mine (BL-34, TI-02..04, lone surrogate and escaped text): `test_pipeline_gaps.py` (1), `integration/test_connections.py` (4).

## Choices
- BL-38: new optional `check_config` in a handler, asked once at start. A bad value marks only that skill "not set up" with the reason; health stays 200.
  `read_count` is 1 to 100.
- BL-40 names: the default and known personalities are held (if neither is installed, the first one). A skill with a phrase starting with a held name is skipped,
  and a command word never removes a held personality. Other newcomers are refused as before.
  Cost: renaming a known personality to a command word (say "Note") now skips that skill instead of refusing the personality.
- BL-40 hooks: a skill router with startup or shutdown handlers, a lifespan or `include_router` is skipped (FastAPI merges these into the app's start).
- `jpeg_size` accepts JPEG only, because a decoder goes by the bytes, not the content type. Wave 2 must call it before any decode.

## Contract changes asked (docs/contracts.md)
- S4 Errors or Routes bullet, add: "`handler.py` may have `def check_config(config) -> str | None` (plain function): a returned reason, or an exception, makes
  the skill answer '<skill> is not set up: <reason>' with status `error`. Asked once at start."
- S4 "Broken or removed", add: "a folder named `core`; a phrase starting with a held personality's name (S10); a router with startup/shutdown handlers,
  a lifespan or an included router." and "Phrases are duplicates when the fixed words are equal and the placeholders stand in the same places, whatever their names."
- S3 Migrations, add: "A file may not hold BEGIN, COMMIT, END, ROLLBACK, SAVEPOINT or RELEASE: it fails."
- S3 built-in phrases: "same `phrase_key`" becomes "same words with placeholders in the same places". The wave 2 editor must use the same duplicate rule.
- S10 Too alike, add: "The default and the known personalities (if neither is installed, the first) are never refused for a command word; a skill whose phrase
  starts with one of their names or mishearings is skipped."
- S8 (audio): "A clip with a sample rate outside 8000-192000 Hz is refused; rate and length are tested before resampling."
- S9, after the 12-megapixel sentence: "Call `core.images.jpeg_size(bytes)` before decoding; it also refuses anything that is not a JPEG."

## Not tested
Docker, Linux, real models, browser, a real recorder's clips, cv2 with `jpeg_size`. No decode memory measurement (tests assert nothing is resampled).
