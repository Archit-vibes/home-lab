# Wave 2 progress (build)

- Merged: preparation (contracts section 14, lock, shared helpers); unlock (eeb3840). After it: pytest 1234 passed, 1 failed; web 147; browser 131.
- Running: voice round 2 (D-064, BS-36, BS-37); dashboard round 2 (BL-46, TF-09).
- Waiting for review: google, smarthome. Order: voice (TF-08), dashboard, google, smarthome.
- Conflict for quality: `tests/integration/test_connections.py::test_a_command_finishes_once_after_its_request_is_lost` (its raw request sends no session cookie).
