# Wave 2 progress (build)

- Merged: preparation, unlock, dashboard (1306 passed, 1 failed; web 172; browser 131), smart home.
- Running: voice round 2 (D-064, BS-36, BS-37).
- Reviewed, waiting for voice (TF-08 before calendar add): google.
- Conflict for quality: `tests/integration/test_connections.py::test_a_command_finishes_once_after_its_request_is_lost` (its raw request sends no session cookie).
