# w3-voice (wave 3)
Task: Kokoro voice, set lines cached as audio, filler, chat skill (R-089, R-096, R-097, R-037, R-038, R-053 voice side, R-063, R-048/49).
Result: done. Files: `core/voice/{kokoro,cache,gateway,fetch,__init__}.py`, `core/{pipeline,app}.py`, `core/skills/__init__.py`, `skills/chat/`, tests, `docs/decisions.md`.
Runs: full `pytest -q` 1852 passed, 1 skipped, 0 failed (an earlier full run had 3 failures, fixed); ruff, mypy and secrets check clean.
`scripts/test_models.py -k voice` 17 passed (real models, synthetic speech).
Kokoro (real, synthetic): 250-character sentence, 14.3 s of audio made in 5.5 s on 4 cores.
Memory (mem_limit 3g): all five models used, longest sentence: peak process 1771 MiB, container 1730 MiB. App start with all lines made: container 1273 MiB.
App in the image: health ok, all 58 lines (5.7 MB) ready about 24 s after start, no onnxruntime errors.
R-048/R-049: covered by the existing tests in `tests/core/test_personalities.py`; no code change.
Changes of behaviour: core set replies are now `fixed=True`; `Skills.fixed_lines` takes an optional personality; `models_dir` needs `python -m core.voice.fetch` again (354 MB).
Not tested: how it sounds (nobody listened), pitch by ear, the phone, the browser tests.
Note: the model test logs onnxruntime affinity lines, apparently from the test-only Piper voices (the app itself logged none).
Questions: none.
